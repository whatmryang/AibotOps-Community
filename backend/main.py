"""AibotOps Community。单管理员、单进程。"""
import asyncio, hmac, json, os, re, secrets, sqlite3, time
from contextlib import asynccontextmanager, closing, contextmanager, suppress
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse
import httpx, paramiko
from fastapi import FastAPI, Depends, HTTPException, Request, WebSocket
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from metrics import parse_metrics
import guard
import delivery, recovery, socket, expert, registration
from typing import Literal
from threading import BoundedSemaphore

VERSION='0.4.0'
LIMIT=30
started=int(time.time())

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.getenv('CE_DATA',ROOT/'data'))
KEYS=Path(os.getenv('CE_KEYS',ROOT/'keys'))
ORIGIN=os.getenv('CE_ORIGIN','http://127.0.0.1:8180').rstrip('/')
ADMIN=os.getenv('CE_ADMIN_SECRET','')
URL=os.getenv('CE_MODEL_URL','')
MODEL=os.getenv('CE_MODEL','')
APIKEY=os.getenv('CE_MODEL_KEY','')
bots=delivery.configured()
sessions={}
attempts={}
busy=Lock()
collecting=set()
slots=BoundedSemaphore(6)

@contextmanager
def db():
    with closing(sqlite3.connect(DATA/'community.sqlite',timeout=4)) as con:
        con.row_factory=sqlite3.Row
        with con:
            yield con

def log(event,target=''):
    with db() as c:
        c.execute("INSERT INTO audit VALUES(?,?,?)",(int(time.time()),event,target))
        c.execute('DELETE FROM audit WHERE rowid <= (SELECT max(rowid)-5000 FROM audit)')

def get(i):
    with db() as c:
        row=c.execute('SELECT * FROM hosts WHERE id=?',(i,)).fetchone()
        if not row:raise HTTPException(404,'主机不存在')
        return dict(row)

@asynccontextmanager
async def lifetime(app):
    if len(ADMIN)<24 or not ADMIN.isascii():
        raise RuntimeError('请先设置至少 24 位的随机 CE_ADMIN_SECRET')
    u=urlparse(ORIGIN)
    if not u.hostname or u.path or u.query or u.fragment or u.username or not (u.scheme=='https' or u.scheme=='http' and u.hostname in {'127.0.0.1','localhost'}):
        raise RuntimeError('CE_ORIGIN 应为本机回环地址或 HTTPS 站点')
    guard.init()
    DATA.mkdir(mode=0o700,exist_ok=True,parents=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS hosts(id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT, address TEXT, port INTEGER, username TEXT, identity TEXT, threshold INTEGER,
          state TEXT DEFAULT '未采集', facts TEXT DEFAULT '{}', ts INTEGER, UNIQUE(address,port));
        CREATE TABLE IF NOT EXISTS audit(ts INTEGER,event TEXT,target TEXT);
        CREATE TABLE IF NOT EXISTS samples(
            id INTEGER PRIMARY KEY AUTOINCREMENT,host INTEGER NOT NULL,ts INTEGER NOT NULL,
            state TEXT NOT NULL,facts TEXT NOT NULL,hint TEXT NOT NULL,source TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS samples_host_id ON samples(host,id);
        """)
        if 'revision' not in {r['name'] for r in c.execute('PRAGMA table_info(hosts)')}:
            c.execute('ALTER TABLE hosts ADD COLUMN revision INTEGER NOT NULL DEFAULT 1')
        if 'threshold' not in {r['name'] for r in c.execute('PRAGMA table_info(samples)')}:
            c.execute('ALTER TABLE samples ADD COLUMN threshold INTEGER')
        if 'kind' not in {r['name'] for r in c.execute('PRAGMA table_info(hosts)')}:
            c.execute("ALTER TABLE hosts ADD COLUMN kind TEXT NOT NULL DEFAULT 'linux'")
        delivery.init(c)
        recovery.init(c,DATA)
        for bot in bots.values():
            c.execute("""UPDATE deliveries SET status='obsolete',due=NULL,error='接收群已变更'
                       WHERE kind=? AND destination<>? AND status IN ('queued','retry','failed')""",
                      (bot.kind,bot.destination))
    async def loop():
        while True:
            await asyncio.sleep(60)
            with db() as c:
                ids=[r[0] for r in c.execute('SELECT id FROM hosts')]
            gate=asyncio.Semaphore(5)
            async def one(i):
                async with gate:
                    try:await asyncio.to_thread(sample,i,'自动')
                    except HTTPException:return
                    except Exception:log('采集异常',str(i))
            await asyncio.gather(*(one(i) for i in ids))
    tasks=[asyncio.create_task(loop()),asyncio.create_task(vault.scheduler())]
    tasks.extend(asyncio.create_task(delivery.worker(db,bot)) for bot in bots.values() if bot.status!='off')
    try:yield
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        sessions.clear()
        attempts.clear()

app=FastAPI(title='AibotOps Community',lifespan=lifetime,docs_url=None,redoc_url=None,openapi_url=None)

@app.middleware('http')
async def headers(req: Request,call_next):
    from fastapi.responses import JSONResponse
    if req.headers.get('host')!=urlparse(ORIGIN).netloc or req.method!='GET' and req.headers.get('origin')!=ORIGIN:
        return JSONResponse({'detail':'站点来源不符'},403)
    res=await call_next(req)
    res.headers.update({'X-Frame-Options':'DENY','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"})
    return res

def auth(req: Request):
    key=req.headers.get('authorization','').removeprefix('Bearer ')
    if sessions.get(key,0)<=time.time():raise HTTPException(401,'请重新登录')
    return key

guard.register(app,auth,log)
clear_preview=expert.register(app,auth,log)
registration.register(app,auth,DATA,log)
vault=recovery.Service(DATA,guard.ROOT,db,get,log,lambda h:connection(h))
vault.register(app,auth)
delivery.register(app,db,bots,auth,log)

@app.get('/api/health')
def health():
    # Public readiness returns no host, policy, configuration or exception data.
    try:
        with db() as c, guard.store() as g:
            c.execute('SELECT id FROM hosts LIMIT 1')
            c.execute('SELECT id FROM samples LIMIT 1')
            c.execute('SELECT id FROM deliveries LIMIT 1')
            guard.policy(g)
        if not (ROOT/'frontend/dist/index.html').is_file():raise ValueError()
    except (sqlite3.Error,OSError,TypeError,ValueError):
        raise HTTPException(503,'服务未就绪')
    return dict(ok=True,version=VERSION)

@app.get('/api/audit')
def audit(q:str='',before:int=0,key=Depends(auth)):
    if not 0<=before<2**63 or len(q)>80:raise HTTPException(422,'筛选条件有误')
    with db() as c:
        rows=list(c.execute("""SELECT rowid AS id,* FROM audit WHERE (?=0 OR rowid<?)
            AND (instr(lower(event),lower(?)) OR instr(lower(target),lower(?)))
            ORDER BY rowid DESC LIMIT 41""",(before,before,q.strip(),q.strip())))
    return dict(items=[dict(r) for r in rows[:40]],before=rows[39]['id'] if len(rows)>40 else 0)

def sample_error(exc):
    if isinstance(exc,paramiko.BadHostKeyException):return '主机指纹发生变化，请通过可信渠道核实'
    if isinstance(exc,paramiko.AuthenticationException):return 'SSH 认证失败，请核对账号与密钥'
    if isinstance(exc,(FileNotFoundError,PermissionError)) or str(exc)=='identity':return '检查密钥文件和 known_hosts 的挂载与权限'
    if isinstance(exc,TimeoutError):return '连接或采集超时，请检查网络和主机负载'
    if isinstance(exc,OSError):return '无法连接，请检查地址、端口和网络'
    if isinstance(exc,paramiko.SSHException):return '检查 SSH 服务、密钥格式与已登记的主机指纹'
    return '未取得有效指标，请核对 /proc 读取权限及 awk、df 输出'

class Login(BaseModel):
    secret:str=Field(max_length=512)

@app.post('/api/login')
async def login(body:Login,req: Request):
    now=time.time()
    ip=req.client.host if req.client else 'local'
    recent=[a for a in attempts.get(ip,[]) if a>now-60]
    if len(recent)>=6:raise HTTPException(429,'请稍后再试')
    if not hmac.compare_digest(body.secret.encode(),ADMIN.encode()):
        if len(attempts)>4096:attempts.pop(next(iter(attempts)),None)
        attempts[ip]=recent+[now]
        log('登录失败')
        guard.record('登录','管理员口令校验失败',ip,'已拒绝')
        raise HTTPException(401,'口令错误')
    sessions.clear()
    key=secrets.token_urlsafe(32)
    sessions[key]=now+3600
    log('管理员登录')
    return {'access':key}

@app.post('/api/logout')
async def logout(key=Depends(auth)):
    sessions.pop(key,None)
    clear_preview(key)
    log('退出登录')
    return {'ok':True}

class Host(BaseModel):
    kind:Literal['linux','database','network','windows']='linux'
    name:str=Field(min_length=1,max_length=40,pattern=r'^[\w .-]+$')
    address:str=Field(max_length=200,pattern=r'^[a-zA-Z0-9][a-zA-Z0-9.-]*$')
    port:int=Field(ge=1,le=65535)
    username:str=Field(max_length=48,pattern=r'^[a-zA-Z_][a-zA-Z0-9_.-]*$')
    identity:str=Field(max_length=60,pattern=r'^[A-Za-z0-9_][A-Za-z0-9_-]*$')
    threshold:int=Field(ge=1,le=100)

class HostUpdate(Host):
    revision:int=Field(ge=1,lt=2**63)

@app.get('/api/status')
def status(key=Depends(auth)):
    with db() as c:
        c.execute('BEGIN')
        hosts=[dict(r) for r in c.execute('SELECT * FROM hosts ORDER BY id')]
        for h in hosts:
            h['facts']=json.loads(h['facts'])
            recent=c.execute('SELECT * FROM samples WHERE host=? ORDER BY id DESC LIMIT 60',(h['id'],))
            h['samples']=[dict(dict(r),facts=json.loads(r['facts'])) for r in recent]
            h['stale']=bool(h['ts'] and time.time()-h['ts']>180)
        return dict(edition='community',version=VERSION,started=started,hosts=hosts,limit=LIMIT,ai=bool(URL and MODEL and APIKEY),
              feishu=bots['feishu'].status=='ready',channels=[delivery.NAMES[k] for k,b in bots.items() if b.status=='ready'],
              audit=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY rowid DESC LIMIT 80')])

@app.post('/api/hosts')
def add(h:Host,key=Depends(auth)):
    if not h.name.strip():raise HTTPException(422,'请输入名称')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT count(*) FROM hosts').fetchone()[0]>=LIMIT:raise HTTPException(409,'社区版最多管理 30 项资产')
        try:c.execute('INSERT INTO hosts(name,address,port,username,identity,threshold,kind) VALUES(?,?,?,?,?,?,?)',(h.name,h.address,h.port,h.username,h.identity,h.threshold,h.kind))
        except sqlite3.IntegrityError:raise HTTPException(409,'该地址和端口已存在')
    log('新增主机',h.name)
    return {'ok':True}

@app.put('/api/hosts/{i}')
def update(i:int,h:HostUpdate,key=Depends(auth)):
    if not h.name.strip():raise HTTPException(422,'请输入名称')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM hosts WHERE id=?',(i,)).fetchone()
        if not old or old['revision']!=h.revision:raise HTTPException(409,'主机已更新，请重新载入')
        if old['kind']!=h.kind:raise HTTPException(409,'类型不可变更，请另建资产')
        changed=[k for k in Host.model_fields if old[k]!=getattr(h,k)]
        if not changed:return dict(id=i)
        replace='port' in changed or 'address' in changed
        delivery.invalidate(c,i)
        values=(h.name,h.address,h.port,h.username,h.identity,h.threshold,h.kind)
        try:
            if replace:
                # A different endpoint must not inherit old incident links or metrics.
                c.execute('DELETE FROM samples WHERE host=?',(i,))
                c.execute('DELETE FROM hosts WHERE id=?',(i,))
                i=c.execute('INSERT INTO hosts(name,address,port,username,identity,threshold,kind) VALUES(?,?,?,?,?,?,?)',values).lastrowid
            else:
                c.execute('UPDATE hosts SET name=?,address=?,port=?,username=?,identity=?,threshold=?,kind=?,revision=revision+1 WHERE id=?',(*values,i))
                if set(changed)-{'name'}:
                    c.execute("UPDATE hosts SET ts=NULL,state='未采集',facts='{}' WHERE id=?",(i,))
        except sqlite3.IntegrityError:raise HTTPException(409,'该地址和端口已存在')
    log('更换主机地址或端口' if replace else '编辑主机',old['name']+' → '+h.name if old['name']!=h.name else h.name)
    return dict(id=i)

@app.delete('/api/hosts/{i}')
def remove(i:int,key=Depends(auth)):
    h=get(i)
    with db() as c:
        if not c.execute('DELETE FROM hosts WHERE id=?',(i,)).rowcount:raise HTTPException(409,'主机已移除')
        delivery.invalidate(c,i)
        c.execute('DELETE FROM samples WHERE host=?',(i,))
    log('移除主机',h['name'])
    return {'ok':True}

def connection(h):
    if h['kind']!='linux':raise HTTPException(409,'仅 Linux 支持 SSH 操作')
    p=KEYS/h['identity']
    if p.is_symlink() or not p.is_file() or p.resolve().parent!=KEYS.resolve():raise ValueError('identity')
    client=paramiko.SSHClient()
    client.load_host_keys(str(KEYS/'known_hosts'))
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    try:
        client.connect(h['address'],port=h['port'],username=h['username'],key_filename=str(p),
          allow_agent=False,look_for_keys=False,timeout=6,banner_timeout=6,auth_timeout=8,channel_timeout=8)
        return client
    except Exception:
        client.close()
        raise

READ=r"""
export LC_ALL=C
awk '/^cpu /{print $2+$3+$4+$5+$6+$7+$8+$9,$5+$6;exit}' /proc/stat
sleep 1
awk '/^cpu /{print $2+$3+$4+$5+$6+$7+$8+$9,$5+$6;exit}' /proc/stat
awk '/^MemTotal:/{t=$2}/^MemAvailable:/{a=$2}END{if(t&&a)printf "@MEM %.1f %d\n",100*(t-a)/t,t/1024}' /proc/meminfo
df -Pk / | awk 'NR==2{gsub("%","",$5);print "@DISK",$5,$4}'
"""
def read_metrics(h):
    with connection(h) as cli:
        _,out,_=cli.exec_command(READ,timeout=10)
        lines=out.read(4096).decode().splitlines()
    a,b=map(int,lines[0].split())
    c,d=map(int,lines[1].split())
    if c<=a or not re.fullmatch(r'@MEM [0-9.]+ \d+',lines[2]) or not re.fullmatch(r'@DISK \d+ \d+',lines[3]):raise ValueError()
    cpu=100*(1-(d-b)/(c-a))
    if not 0<=cpu<=100:raise ValueError()
    m=parse_metrics(f'@CPU {cpu:.2f}\n'+lines[2]+'\n'+lines[3])
    return {k:m[k+'_percent'] for k in ('cpu','mem','disk')}

def sample(i,source='手动'):
    with busy:
        if i in collecting or not slots.acquire(False):raise HTTPException(409,'正在采集，稍后重试')
        collecting.add(i)
    try:
        h=get(i)
        hint=''
        try:
            if h['kind']=='linux':
                facts=read_metrics(h)
                high=[lab for k,lab in [('cpu','CPU'),('mem','内存'),('disk','磁盘')] if facts[k]>=h['threshold']]
                state='、'.join(high)+'超限' if high else '正常'
            else:
                start=time.monotonic()
                with socket.create_connection((h['address'],h['port']),timeout=5):
                    facts={'tcp_ms':round((time.monotonic()-start)*1000,1)}
                state='正常'
        except Exception as exc:
            facts={};state='采集失败';hint=sample_error(exc) if h['kind']=='linux' else '登记的 TCP 服务不可达'
        now=int(time.time())
        payload=json.dumps(facts)
        with db() as c:
            if not c.execute('UPDATE hosts SET state=?,facts=?,ts=? WHERE id=? AND revision=?',(state,payload,now,i,h['revision'])).rowcount:
                raise HTTPException(409,'采集期间主机配置已变更，请重新采集')
            c.execute('INSERT INTO samples(host,ts,state,facts,hint,source,threshold) VALUES(?,?,?,?,?,?,?)',(i,now,state,payload,hint,source,h['threshold']))
            c.execute('DELETE FROM samples WHERE host=? AND id<=(SELECT id FROM samples WHERE host=? ORDER BY id DESC LIMIT 1 OFFSET 60)',(i,i))
            if state!=h['state'] and (state!='正常' or h['state']!='未采集'):
                delivery.enqueue(c,bots.values(),h,state,now)
        if state!=h['state']:
            log(state,h['name'])
            if state!='正常':guard.record('监控',state,h['name'],'请核查',i)
        return {'state':state}
    finally:
        with busy:
            collecting.discard(i)
            slots.release()

@app.post('/api/hosts/{i}/sample')
def collect(i:int,key=Depends(auth)):
    return sample(i)

@app.post('/api/hosts/{i}/explain')
def explain(i:int,key=Depends(auth)):
    h=get(i)
    if h['kind']!='linux':raise HTTPException(409,'仅支持 Linux 资源指标')
    if not URL.startswith('https://') or not MODEL or not APIKEY:raise HTTPException(409,'请配置模型 HTTPS 接口')
    if not json.loads(h['facts']) or not h['ts'] or time.time()-h['ts']>180:
        raise HTTPException(409,'请重新采集最新指标')
    try:
        data={'model':MODEL,'messages':[{'role':'user','content':'仅根据这组 Linux 指标百分比，用中文简述风险与人工检查建议，不要生成命令。'+h['facts']}],'max_tokens':400}
        r=httpx.post(URL,headers={'Authorization':'Bearer '+APIKEY},json=data,timeout=25,trust_env=False)
        r.raise_for_status()
        text=r.json()['choices'][0]['message']['content']
        if not text:raise ValueError()
    except Exception:raise HTTPException(502,'模型暂不可用')
    log('AI 指标解读',h['name'])
    return {'text':text[:3000]}

@app.websocket('/api/terminal/{i}')
async def terminal(ws:WebSocket,i:int):
    if ws.headers.get('origin')!=ORIGIN or ws.headers.get('host')!=urlparse(ORIGIN).netloc:
        return await ws.close(code=1008)
    await ws.accept()
    cli=ch=h=None
    try:
        key=await asyncio.wait_for(ws.receive_text(),5)
        if sessions.get(key,0)<=time.time():return
        h=get(i)
        if h['kind']!='linux':return
        cli=await asyncio.to_thread(connection,h)
        ch=await asyncio.to_thread(cli.invoke_shell,term='xterm-256color',width=100,height=30)
        ch.settimeout(6)
        log('终端连接',h['name'])
        while sessions.get(key,0)>time.time() and not ch.closed:
            if ch.recv_ready():
                await ws.send_bytes(ch.recv(32768))
                if ch.recv_ready():await asyncio.sleep(0)
            try:data=await asyncio.wait_for(ws.receive_json(),0.05)
            except asyncio.TimeoutError:continue
            if 'input' in data:await asyncio.to_thread(ch.sendall,data['input'][:8192].encode())
            elif 'cols' in data:await asyncio.to_thread(ch.resize_pty,max(10,min(300,int(data['cols']))),max(5,min(150,int(data['rows']))))
    except Exception:
        if h and not ch:
            log('终端连接失败',h['name'])
            guard.record('终端','SSH 连接失败',h['name'],'连接未建立',i)
    finally:
        with suppress(EOFError,OSError):
            if ch:ch.close()
        if cli:cli.close()
        if ch:log('终端断开',h['name'])
        with suppress(Exception):await ws.close()

if (ROOT/'frontend/dist').is_dir():
    app.mount('/',StaticFiles(directory=ROOT/'frontend/dist',html=True))

