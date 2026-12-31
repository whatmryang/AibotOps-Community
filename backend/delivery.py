"""Persistent, single-process delivery queue for Community group bots."""
import asyncio
import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import os
import re
import time
from urllib.parse import urlencode

import httpx
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

NAMES = {'feishu': '飞书', 'wecom': '企业微信', 'dingtalk': '钉钉'}
ENDPOINTS = {
    'feishu': r'https://open\.feishu\.cn/open-apis/bot/v2/hook/[A-Za-z0-9_-]+',
    'wecom': r'https://qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[A-Za-z0-9_-]+',
    'dingtalk': r'https://oapi\.dingtalk\.com/robot/send\?access_token=[A-Za-z0-9_-]+',
}
DELAYS = (60, 300, 900)


@dataclass(frozen=True)
class Bot:
    kind: str
    url: str = field(repr=False)
    secret: str = field(default='', repr=False)

    @property
    def status(self):
        if not self.url:
            return 'off'
        return 'ready' if re.fullmatch(ENDPOINTS[self.kind], self.url) else 'invalid'

    @property
    def destination(self):
        return hashlib.sha256(self.url.encode()).hexdigest()


def configured():
    return {k: Bot(k, os.getenv('CE_'+k.upper(), '').strip(),
                   os.getenv('CE_'+k.upper()+'_SECRET', '').strip() if k != 'wecom' else '')
            for k in NAMES}


def signature(key, message):
    return base64.b64encode(hmac.digest(key.encode(), message.encode(), 'sha256')).decode()


def send(bot, text):
    """Return a safe error category and whether another attempt is appropriate."""
    if bot.status != 'ready':
        return '机器人地址未配置或格式不符', False
    url = bot.url
    if bot.kind == 'feishu':
        payload = {'msg_type': 'text', 'content': {'text': text}}
        if bot.secret:
            stamp = str(int(time.time()))
            payload.update(timestamp=stamp, sign=signature(stamp+'\n'+bot.secret, ''))
    else:
        payload = {'msgtype': 'text', 'text': {'content': text}}
        if bot.kind == 'dingtalk' and bot.secret:
            stamp = str(int(time.time()*1000))
            signed = signature(bot.secret, stamp+'\n'+bot.secret)
            url += '&'+urlencode({'timestamp': stamp, 'sign': signed})
    try:
        response = httpx.post(url, json=payload, timeout=6, trust_env=False, follow_redirects=False)
        if response.status_code != 200:
            code = response.status_code
            return 'HTTP '+str(code), code in (408, 429) or code >= 500
        reply = response.json()
        if not isinstance(reply, dict):
            return '回执格式异常', True
        code = reply.get('code', reply.get('StatusCode')) if bot.kind == 'feishu' else reply.get('errcode')
        if type(code) is not int:
            return '缺少有效回执', True
        if code:
            return '渠道拒绝 · 错误码 '+str(code), True
        return '', False
    except httpx.TimeoutException:
        return '请求超时', True
    except httpx.HTTPError:
        return '网络连接失败', True
    except (ValueError, TypeError):
        return '回执解析失败', True


class Manual(BaseModel):
    attempts: int = Field(ge=0, lt=2**31)


def init(c):
    c.executescript("""
        CREATE TABLE IF NOT EXISTS deliveries(
          id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, destination TEXT NOT NULL,
          host INTEGER, name TEXT NOT NULL, state TEXT NOT NULL, created INTEGER NOT NULL,
          status TEXT NOT NULL, due INTEGER, attempts INTEGER DEFAULT 0, updated INTEGER NOT NULL,
          error TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS delivery_work ON deliveries(kind,status,due);
        CREATE INDEX IF NOT EXISTS delivery_host ON deliveries(host,id);
    """)
    # There is one worker per channel. After a restart the last receipt may be unknown.
    c.execute("""UPDATE deliveries SET status='failed', error='服务重启，投递结果未知，请先检查群消息',
                 due=NULL WHERE status='sending'""")


def invalidate(c, host):
    c.execute("""UPDATE deliveries SET status='obsolete', error='主机配置或状态已变化',due=NULL
                 WHERE host=? AND status IN ('queued','retry','failed')""", (host,))


def enqueue(c, bots, host, state, now):
    if host:
        invalidate(c, host['id'])
    for bot in bots:
        if bot.status == 'off':
            continue
        c.execute("""INSERT INTO deliveries(kind,destination,host,name,state,created,status,due,updated)
                     VALUES(?,?,?,?,?,?,'queued',?,?)""",
                  (bot.kind, bot.destination, host['id'] if host else None,
                   host['name'] if host else '通知测试', state, now, now, now))
    c.execute("""DELETE FROM deliveries WHERE id <= (SELECT id FROM deliveries ORDER BY id DESC LIMIT 1 OFFSET 1000)
                 AND status NOT IN ('sending','queued','retry')""")


def current(c, row, bot):
    if row['destination'] != bot.destination:
        return False
    if row['host'] is None:
        return True
    return bool(c.execute("""SELECT 1 FROM hosts WHERE id=? AND state=? AND name=?
                          AND NOT EXISTS(SELECT 1 FROM deliveries WHERE host=? AND kind=? AND id>?)""",
                          (row['host'],row['state'],row['name'],row['host'],row['kind'],row['id'])).fetchone())


def dispatch(db, bot):
    now = int(time.time())
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute("""SELECT * FROM deliveries WHERE kind=? AND status IN ('queued','retry')
                         AND due<=? ORDER BY due,id LIMIT 1""", (bot.kind,now)).fetchone()
        if not row:
            return
        if not current(c, row, bot):
            c.execute("UPDATE deliveries SET status='obsolete',due=NULL,error='目标或状态已变化' WHERE id=?", (row['id'],))
            return
        c.execute("UPDATE deliveries SET status='sending',attempts=attempts+1,updated=?,due=NULL WHERE id=?", (now,row['id']))
    try:
        error, transient = send(bot, 'AibotOps · '+row['name']+' · '+row['state'])
    except Exception:
        # Never copy provider URLs, response bodies or exception strings into logs.
        error, transient = '发送异常，请检查渠道配置', False
    now = int(time.time())
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        due = None
        status = 'sent'
        if error:
            if not current(c,row,bot):
                status = 'obsolete'
            elif transient and row['attempts'] < len(DELAYS):
                status, due = 'retry', now + DELAYS[row['attempts']]
            else:
                status = 'failed'
        c.execute("""UPDATE deliveries SET status=?,error=?,due=?,updated=? WHERE id=? AND status='sending'""",
                  (status,error,due,now,row['id']))
        if status == 'failed':
            c.execute("INSERT INTO audit VALUES(?,?,?)",(now,NAMES[bot.kind]+'通知失败',row['name']))
            c.execute('DELETE FROM audit WHERE rowid <= (SELECT max(rowid)-5000 FROM audit)')


async def worker(db, bot):
    import sqlite3
    while True:
        try:
            await asyncio.to_thread(dispatch,db,bot)
        except sqlite3.Error:
            # A busy database must not stop subsequent deliveries.
            await asyncio.sleep(5)
        await asyncio.sleep(2)


def register(app,db,bots,auth,log):
    def channels():
        return [dict(kind=b.kind,name=NAMES[b.kind],status=b.status,signed=bool(b.secret)) for b in bots.values()]

    @app.get('/api/deliveries')
    def history(kind:str='',status:str='',before:int=0,key=Depends(auth)):
        if (kind and kind not in bots) or not 0<=before<2**63 or status not in ('','sent','queued','retry','failed','sending','obsolete'):
            raise HTTPException(422,'筛选条件有误')
        with db() as c:
            rows=c.execute("""SELECT * FROM deliveries WHERE (?='' OR kind=?) AND (?='' OR status=?)
                            AND (?=0 OR id<?) ORDER BY id DESC LIMIT 31""",
                           (kind,kind,status,status,before,before)).fetchall()
            items=[]
            for row in rows[:30]:
                bot=bots[row['kind']]
                item=dict(row)
                item.pop('destination')
                item['can_resend']=row['status']=='failed' and bot.status=='ready' and current(c,row,bot)
                items.append(item)
        return dict(channels=channels(),items=items,before=items[-1]['id'] if len(rows)>30 else 0)

    @app.post('/api/deliveries/test/{kind}')
    def test(kind:str,key=Depends(auth)):
        bot=bots.get(kind)
        if not bot or bot.status!='ready':
            raise HTTPException(409,'请先核对该渠道的机器人配置')
        now=int(time.time())
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("""SELECT 1 FROM deliveries WHERE kind=? AND host IS NULL
                          AND (created>? OR status IN ('queued','retry','sending'))""",(kind,now-60)).fetchone():
                raise HTTPException(429,'该渠道已有测试任务或距上次测试不足一分钟')
            enqueue(c,[bot],None,'这是一条测试消息',now)
        log('测试告警渠道',NAMES[kind])
        return {'queued':True}

    @app.post('/api/deliveries/{i}/resend')
    def resend(i:int,body:Manual,key=Depends(auth)):
        if not 0<i<2**63:
            raise HTTPException(422,'记录编号有误')
        now=int(time.time())
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM deliveries WHERE id=?',(i,)).fetchone()
            if not row or row['status']!='failed' or row['attempts']!=body.attempts:
                raise HTTPException(409,'记录状态已变化，请刷新后核对')
            bot=bots[row['kind']]
            if bot.status!='ready' or not current(c,row,bot):
                raise HTTPException(409,'主机、状态或接收群已变更，不能补发')
            c.execute("UPDATE deliveries SET status='queued',due=?,updated=?,error='' WHERE id=?",(now,now,i))
        log('手动补发通知',NAMES[row['kind']]+' #'+str(i))
        return {'queued':True}
