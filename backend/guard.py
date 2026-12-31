"""AibotOps Community · 事件中心与 Nginx auth_request 策略服务。"""
from collections import OrderedDict
from contextlib import closing, contextmanager, asynccontextmanager
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Literal
from urllib.parse import unquote
import os, re, sqlite3, time
from fastapi import FastAPI, HTTPException, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator

ROOT=Path(os.getenv('CE_SECURITY_DIR',Path(os.getenv('CE_DATA',Path(__file__).resolve().parents[1]/'data'))/'security'))

@contextmanager
def store():
    with closing(sqlite3.connect(ROOT/'events.sqlite',timeout=4)) as c:
        c.row_factory=sqlite3.Row
        with c:yield c

class Policy(BaseModel):
    mode: Literal['monitor','block']='monitor'
    networks:list[str]=Field(default_factory=list,max_length=64)
    paths:list[str]=Field(default_factory=list,max_length=64)
    per_minute:int=Field(default=120,ge=0,le=50000)
    sensitive:bool=True
    @field_validator('networks')
    @classmethod
    def valid_networks(cls,items):
        return sorted({str(ip_network(x.strip(),strict=True)) for x in items})
    @field_validator('paths')
    @classmethod
    def valid_paths(cls,items):
        for p in items:
            if not re.fullmatch(r'/[a-zA-Z0-9_.-][a-zA-Z0-9_./-]{0,126}',p) or '..' in p or '//' in p:
                raise ValueError('请输入单独的 URL 路径前缀')
        return sorted({p.rstrip('/').lower() for p in items})

def init():
    ROOT.mkdir(exist_ok=True,parents=True,mode=0o700)
    with store() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT,
          last INTEGER, category TEXT, reason TEXT, src TEXT, action TEXT, total INTEGER, resolved INTEGER);
        CREATE INDEX IF NOT EXISTS idx_events ON events(category,src,reason,action,last);
        CREATE TABLE IF NOT EXISTS heartbeat (id INTEGER PRIMARY KEY, ts INTEGER);
        CREATE TABLE IF NOT EXISTS policy_change(
          id INTEGER PRIMARY KEY,revision INTEGER NOT NULL,previous TEXT,changed INTEGER);
        """)
        c.execute('BEGIN IMMEDIATE')
        cols={r['name'] for r in c.execute('PRAGMA table_info(events)')}
        if 'host_id' not in cols:c.execute('ALTER TABLE events ADD COLUMN host_id INTEGER')
        if 'note' not in cols:c.execute("ALTER TABLE events ADD COLUMN note TEXT NOT NULL DEFAULT ''")
        c.execute('INSERT OR IGNORE INTO policy VALUES(1,?)',(Policy().model_dump_json(),))
        c.execute('INSERT OR IGNORE INTO policy_change VALUES(1,1,NULL,NULL)')

def record(kind,reason,src,action,host_id=None):
    now=int(time.time())
    with store() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT id FROM events WHERE category=? AND src=? AND reason=? AND action=? AND host_id IS ? AND resolved=0 AND last>? ORDER BY last DESC LIMIT 1',
                    (kind,src,reason,action,host_id,now-60)).fetchone()
        if r:
            c.execute('UPDATE events SET last=?,total=total+1 WHERE id=?',(now,r[0]))
        else:
            c.execute('INSERT INTO events(last,category,reason,src,action,total,resolved,host_id) VALUES(?,?,?,?,?,1,0,?)',(now,kind,reason,src,action,host_id))
            c.execute('DELETE FROM events WHERE id<=(SELECT max(id)-5000 FROM events)')

def policy(c):
    return Policy.model_validate_json(c.execute('SELECT body FROM policy WHERE id=1').fetchone()[0])

class Revision(BaseModel):
    revision:int=Field(ge=1,lt=2**63)

class Update(Revision):
    policy:Policy

class Acknowledge(BaseModel):
    total:int=Field(ge=1,lt=2**63)
    note:str=Field(default='',max_length=240)

def change(revision,new=None):
    with store() as c:
        c.execute('BEGIN IMMEDIATE')
        rev,prior=c.execute('SELECT revision,previous FROM policy_change WHERE id=1').fetchone()
        if revision!=rev:raise HTTPException(409,'策略已更新，请重新载入后核对')
        if new is None:
            if prior is None:raise HTTPException(409,'没有上一版策略')
            new=Policy.model_validate_json(prior)
        current=policy(c)
        if current==new:return rev
        c.execute('UPDATE policy_change SET revision=revision+1,previous=?,changed=? WHERE id=1',
                  (current.model_dump_json(),int(time.time())))
        c.execute('UPDATE policy SET body=? WHERE id=1',(new.model_dump_json(),))
        return rev+1

def register(app,auth,log):
    @app.get('/api/security')
    def list_events(category:Literal['全部','WAF','登录','终端','监控']='全部',pending:bool=False,q:str='',key=Depends(auth)):
        if len(q)>80:raise HTTPException(422,'搜索词过长')
        with store() as c:
            c.execute('BEGIN')
            rows=c.execute("""SELECT * FROM events WHERE (?='全部' OR category=?) AND (?=0 OR resolved=0)
                AND (instr(lower(src),lower(?)) OR instr(lower(reason),lower(?)) OR instr(lower(note),lower(?)))
                ORDER BY last DESC,id DESC LIMIT 100""",(category,category,pending,q.strip(),q.strip(),q.strip()))
            count=c.execute('SELECT count(*) FROM events WHERE resolved=0').fetchone()[0]
            beat=c.execute('SELECT ts FROM heartbeat WHERE id=1').fetchone()
            rev,prev,ts=c.execute('SELECT revision,previous,changed FROM policy_change WHERE id=1').fetchone()
            return dict(events=[dict(r) for r in rows],pending=count,policy=policy(c),connected=bool(beat and time.time()-beat[0]<45),
                        revision=rev,previous=Policy.model_validate_json(prev) if prev else None,changed=ts,heartbeat=beat[0] if beat else None)

    @app.post('/api/security/events/{event}/resolve')
    def resolve(event:int,body:Acknowledge,key=Depends(auth)):
        with store() as c:
            if not c.execute('UPDATE events SET resolved=?,note=? WHERE id=? AND resolved=0 AND total=?',(int(time.time()),body.note.strip(),event,body.total)).rowcount:
                raise HTTPException(409,'事件有新命中、已确认或已轮转，请刷新')
        log('确认安全事件',str(event))
        return dict(ok=True)

    @app.post('/api/security/policy')
    def save(body:Update,key=Depends(auth)):
        rev=change(body.revision,body.policy)
        if rev!=body.revision:log('更新 WAF 策略',f'v{rev} · '+('拦截' if body.policy.mode=='block' else '观察'))
        return dict(revision=rev)

    @app.post('/api/security/rollback')
    def rollback(body:Revision,key=Depends(auth)):
        rev=change(body.revision)
        log('回退 WAF 策略',f'v{rev}')
        return dict(revision=rev)

@asynccontextmanager
async def lifecycle(app):
    init()
    yield

gate=FastAPI(lifespan=lifecycle,docs_url=None,redoc_url=None,openapi_url=None)
buckets=OrderedDict()

def inspect(p,ip,uri,method):
    if p.per_minute:
        minute=int(time.time())//60
        k=(str(ip),minute)
        buckets[k]=buckets.get(k,0)+1
        if len(buckets)>20000:buckets.popitem(last=False)
        if buckets[k]>p.per_minute:return '单个来源超过每分钟限制'
    if any(ip in ip_network(s) for s in p.networks):return '来源地址限制'
    if method.upper() in {'TRACE','TRACK','CONNECT'}:return '受限请求方法'
    path=unquote(uri.partition('?')[0]).lower().replace('\\','/')
    if not path.startswith('/') or any(ord(c)<32 for c in path):return '路径格式异常'
    if '..' in path.split('/'):return '异常路径层级'
    path='/'+'/'.join(v for v in path.split('/') if v not in ('','.'))
    if p.sensitive and re.search(r'/(?:\.git|\.svn|\.env(?:\.[^/]*)?|\.htaccess|\.htpasswd|\.ssh)(?:/|$)',path):
        return '敏感文件访问'
    if any(path==s or path.startswith(s+'/') for s in p.paths):return '路径限制'
    return ''

@gate.get('/health')
def health():
    with store() as c:c.execute('INSERT OR REPLACE INTO heartbeat VALUES(1,?)',(int(time.time()),))
    return {'ok':True}

@gate.api_route('/check',methods=['GET','HEAD','POST','PUT','DELETE','OPTIONS','PATCH'])
async def check(req:Request):
    try:ip=ip_address(req.headers.get('x-peer',''))
    except ValueError:return Response(status_code=403)
    with store() as c:p=policy(c)
    reason=inspect(p,ip,req.headers.get('x-uri',''),req.headers.get('x-verb',''))
    if reason:
        deny=p.mode=='block'
        record('WAF',reason,str(ip),'已拦截' if deny else '仅记录')
        if deny:return Response(status_code=403)
    return Response(status_code=204)

