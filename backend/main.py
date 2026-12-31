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

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.getenv('CE_DATA',ROOT/'data'))
KEYS=Path(os.getenv('CE_KEYS',ROOT/'keys'))
ORIGIN=os.getenv('CE_ORIGIN','http://127.0.0.1:8180').rstrip('/')
ADMIN=os.getenv('CE_ADMIN_SECRET','')
URL=os.getenv('CE_MODEL_URL','')
MODEL=os.getenv('CE_MODEL','')
APIKEY=os.getenv('CE_MODEL_KEY','')
HOOK=os.getenv('CE_FEISHU','')
sessions={}
attempts={}
busy=Lock()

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
        """)
    async def loop():
        while True:
            await asyncio.sleep(60)
            with db() as c:
                ids=[r[0] for r in c.execute('SELECT id FROM hosts')]
            for i in ids:
                try:await asyncio.to_thread(sample,i)
                except HTTPException:continue
                except Exception:log('采集异常',str(i))
    task=asyncio.create_task(loop())
    try:yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):await task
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
    log('退出登录')
    return {'ok':True}

class Host(BaseModel):
    name:str=Field(min_length=1,max_length=40,pattern=r'^[\w .-]+$')
    address:str=Field(max_length=200,pattern=r'^[a-zA-Z0-9][a-zA-Z0-9.-]*$')
    port:int=Field(ge=1,le=65535)
    username:str=Field(max_length=48,pattern=r'^[a-zA-Z_][a-zA-Z0-9_.-]*$')
    identity:str=Field(max_length=60,pattern=r'^[A-Za-z0-9_][A-Za-z0-9_-]*$')
    threshold:int=Field(ge=1,le=100)

@app.get('/api/status')
def status(key=Depends(auth)):
    with db() as c:
        hosts=[dict(r) for r in c.execute('SELECT * FROM hosts ORDER BY id')]
        for h in hosts:h['facts']=json.loads(h['facts'])
        return dict(edition='community',hosts=hosts,limit=3,ai=bool(URL and MODEL and APIKEY),feishu=bool(HOOK),
              audit=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY rowid DESC LIMIT 80')])

@app.post('/api/hosts')
def add(h:Host,key=Depends(auth)):
    if not h.name.strip():raise HTTPException(422,'请输入名称')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT count(*) FROM hosts').fetchone()[0]>=3:raise HTTPException(409,'社区版最多管理 3 台主机')
        try:c.execute('INSERT INTO hosts(name,address,port,username,identity,threshold) VALUES(?,?,?,?,?,?)',(h.name,h.address,h.port,h.username,h.identity,h.threshold))
        except sqlite3.IntegrityError:raise HTTPException(409,'该地址和端口已存在')
    log('新增主机',h.name)
    return {'ok':True}

@app.delete('/api/hosts/{i}')
def remove(i:int,key=Depends(auth)):
    h=get(i)
    with db() as c:c.execute('DELETE FROM hosts WHERE id=?',(i,))
    log('移除主机',h['name'])
    return {'ok':True}

def connection(h):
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

def notify(h,state):
    if not HOOK:return
    try:
        if not HOOK.startswith('https://open.feishu.cn/open-apis/bot/v2/hook/'):raise ValueError()
        res=httpx.post(HOOK,json={'msg_type':'text','content':{'text':'AibotOps · '+h['name']+' · '+state}},timeout=6,trust_env=False)
        res.raise_for_status()
        j=res.json()
        if j.get('code',j.get('StatusCode'))!=0:raise ValueError()
    except Exception:log('飞书通知失败',h['name'])

def sample(i):
    if not busy.acquire(False):raise HTTPException(409,'正在采集，稍后重试')
    try:
        h=get(i)
        try:
            facts=read_metrics(h)
            high=[lab for k,lab in [('cpu','CPU'),('mem','内存'),('disk','磁盘')] if facts[k]>=h['threshold']]
            state='、'.join(high)+'超限' if high else '正常'
        except Exception:
            facts={};state='采集失败'
        with db() as c:
            if not c.execute('UPDATE hosts SET state=?,facts=?,ts=? WHERE id=?',(state,json.dumps(facts),int(time.time()),i)).rowcount:return
        if state!=h['state']:
            log(state,h['name'])
            if state!='正常':guard.record('监控',state,h['name'],'请核查')
            if state!='正常' or h['state']!='未采集':notify(h,state)
        return {'state':state}
    finally:busy.release()

@app.post('/api/hosts/{i}/sample')
def collect(i:int,key=Depends(auth)):
    return sample(i)

@app.post('/api/hosts/{i}/explain')
def explain(i:int,key=Depends(auth)):
    h=get(i)
    if not URL.startswith('https://') or not MODEL or not APIKEY:raise HTTPException(409,'请配置模型 HTTPS 接口')
    if not json.loads(h['facts']):raise HTTPException(409,'请先采集指标')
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
            guard.record('终端','SSH 连接失败',h['name'],'连接未建立')
    finally:
        with suppress(EOFError,OSError):
            if ch:ch.close()
        if cli:cli.close()
        if ch:log('终端断开',h['name'])
        with suppress(Exception):await ws.close()

if (ROOT/'frontend/dist').is_dir():
    app.mount('/',StaticFiles(directory=ROOT/'frontend/dist',html=True))

