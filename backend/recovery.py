"""Community encrypted archive. Single worker, trusted local storage, no in-place restores."""
import asyncio,hashlib,json,os,re,secrets,shutil,sqlite3,stat,struct,tempfile,time
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path,PurePosixPath
from threading import Lock
from typing import Literal
from cryptography.fernet import Fernet
from fastapi import HTTPException,Depends
from pydantic import BaseModel,ConfigDict,Field

CST=timezone(timedelta(hours=8))
BLOCK=1024*1024
ID=re.compile('[a-f0-9]{32}')
SOURCE=os.getenv('CE_EXPORT_DIR','').rstrip('/')
def export_ready():
    return bool(re.fullmatch(r'/(?:srv|mnt|opt|data|home)/[A-Za-z0-9_./-]+',SOURCE)
                and '..' not in SOURCE.split('/') and '.' not in SOURCE.split('/') and '//' not in SOURCE)

def init(c,data):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS archive_plan(host INTEGER PRIMARY KEY,hour INTEGER,revision INTEGER,
        enabled INTEGER,last_day TEXT,host_version INTEGER,exercise INTEGER,source TEXT);
    CREATE TABLE IF NOT EXISTS archive_log(id TEXT PRIMARY KEY,host INTEGER,label TEXT,created INTEGER,
        state TEXT,bytes INTEGER DEFAULT 0,files INTEGER DEFAULT 0,sha TEXT DEFAULT '',tested INTEGER DEFAULT 0,
        checked INTEGER DEFAULT 0,restored TEXT DEFAULT '',note TEXT DEFAULT '');
    UPDATE archive_log SET state='failed',note='执行中断，请核对备份目录' WHERE state='running';
    """)
    key=data/'backup.key'
    if not key.exists() and not c.execute("select 1 from archive_log limit 1").fetchone():
        with os.fdopen(os.open(key,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:
            f.write(Fernet.generate_key())

def ensure(expr):
    if not expr:raise ValueError("Invalid archive")

def reserve(folder,size=0):
    if shutil.disk_usage(folder).free<size+128*1024**2:raise OSError("Insufficient free space")

def frames(stream,cipher,key,writing):
    """Bind each authenticated frame to the archive ID, position, and content type."""
    position=0
    def frame(data=None):
        nonlocal position
        prefix=key.encode('ascii')+struct.pack('>Q',position)
        position+=1
        if writing:
            token=cipher.encrypt(prefix+data)
            stream.write(struct.pack('>I',len(token)))
            stream.write(token)
        else:
            length=struct.unpack('>I',stream.read(4))[0]
            ensure(0<length<2*BLOCK)
            token=stream.read(length)
            ensure(len(token)==length)
            value=cipher.decrypt(token)
            ensure(value.startswith(prefix))
            return value[len(prefix):]
    return frame

def name_ok(name):
    path=PurePosixPath(name)
    ensure(name and not path.is_absolute() and name==str(path) and name!='.' and '..' not in path.parts
           and '\\' not in name and '\0' not in name and len(name.encode())<=4096)
    return path

def write_archive(path,cipher,key,files):
    with path.open('xb') as f:
        add=frames(f,cipher,key,True)
        n=0
        for name,length,src in files:
            name_ok(name)
            ensure(length>=0)
            reserve(path.parent)
            add(b'F'+json.dumps([name,length]).encode())
            while length:
                data=src.read(min(BLOCK,length))
                ensure(0<len(data)<=length)
                reserve(path.parent,2*len(data))
                add(b'D'+data)
                length-=len(data)
            ensure(not src.read(1))
            n+=1
        ensure(n)
        add(b'E')
        f.flush()
        os.fsync(f.fileno())

def read_archive(path,cipher,key,out=None):
    ensure(ID.fullmatch(key) and path.is_file() and not path.is_symlink())
    with path.open('rb') as f:
        read=frames(f,cipher,key,False)
        n=0
        while True:
            tag=read()
            if tag==b'E':
                ensure(n and not f.read(1))
                return n
            ensure(tag[:1]==b'F')
            name,length=json.loads(tag[1:])
            part=name_ok(name)
            ensure(type(length) is int and length>=0)
            target=None
            if out:
                reserve(out,length)
                dest=out/part
                dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                target=dest.open('xb')
            try:
                while length:
                    data=read()
                    ensure(data[:1]==b'D' and 0<len(data)-1<=length)
                    if target:target.write(data[1:])
                    length-=len(data)-1
            finally:
                if target:target.close()
            n+=1

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def validate_sqlite(folder):
    for name,table in [('community.sqlite','hosts'),('events.sqlite','events')]:
        with closing(sqlite3.connect((folder/name).as_uri()+'?mode=ro',uri=True)) as c:
            ensure(c.execute('pragma integrity_check').fetchall()==[('ok',)])
            c.execute('select count(*) from '+table)

def snapshots(data,security,temp):
    for origin,name in [(data,'community.sqlite'),(security,'events.sqlite')]:
        reserve(temp,(origin/name).stat().st_size)
        dest=temp/name
        with closing(sqlite3.connect((origin/name).resolve().as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(dest)) as dst:
            src.backup(dst,pages=256)
        with dest.open('rb') as f:yield name,dest.stat().st_size,f

def export_files(client):
    ensure(export_ready())
    with client.open_sftp() as s:
        s.get_channel().settimeout(60)
        ensure(s.normalize(SOURCE)==SOURCE and stat.S_ISDIR(s.lstat(SOURCE).st_mode))
        def walk(folder):
            for entry in s.listdir_iter(folder):
                name=entry.filename
                ensure(name not in ('.','..') and '/' not in name and '\\' not in name)
                path=folder+'/'+name
                meta=s.lstat(path)
                ensure(not stat.S_ISLNK(meta.st_mode) and s.normalize(path)==path)
                if stat.S_ISDIR(meta.st_mode):yield from walk(path)
                else:
                    ensure(stat.S_ISREG(meta.st_mode))
                    with s.open(path,'rb') as f:yield 'files/'+path[len(SOURCE)+1:],meta.st_size,f
                    after=s.lstat(path)
                    ensure((after.st_size,after.st_mtime)==(meta.st_size,meta.st_mtime))
        yield from walk(SOURCE)

class Policy(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    host:int=Field(ge=0,lt=2**63)
    hour:int=Field(ge=0,le=23)
    enabled:bool
    exercise:bool
    revision:int=Field(ge=0,lt=2**63)

class Action(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    kind:Literal['backup','verify','restore','exercise']
    host:int=Field(ge=0,lt=2**63)
    point:str=Field(default='',pattern='^(|[a-f0-9]{32})$')
    confirm:bool

class Service:
    def __init__(self,data,security,db,get,log,connection):
        self.data,self.security,self.db,self.get,self.log,self.connection=data,security,db,get,log,connection
        self.root=Path(os.getenv('CE_VAULT',data/'backups'))
        self.lock=Lock()
    def source(self,host):
        if not host:return dict(name='控制台与安全中心',revision=0)
        h=self.get(host)
        if h['kind']!='linux' or not export_ready():raise HTTPException(409,'请先配置 Linux 只读导出目录')
        return h
    def run(self,job,exercise=False,version=None):
        if not self.lock.acquire(False):raise HTTPException(409,'已有备份或恢复任务')
        key=job.point or secrets.token_hex(16)
        new=job.kind=='backup'
        tracked=False
        try:
            if not job.confirm or bool(job.point)==new:raise HTTPException(422,'请核对恢复点与操作')
            if new:
                h=self.source(job.host)
                if version is not None and version!=h['revision']:raise HTTPException(409,'资产已变更')
                with self.db() as c:
                    c.execute("insert into archive_log(id,host,label,created,state) values(?,?,?,?,'running')",
                              (key,job.host,h['name'],int(time.time())))
            else:
                with self.db() as c:
                    old=c.execute('select * from archive_log where id=? and host=?',(key,job.host)).fetchone()
                if not old or not old['sha']:raise HTTPException(404,'恢复点不可用')
            tracked=True
            self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
            cipher=Fernet((self.data/'backup.key').read_bytes())
            path=self.root/(key+'.abv')
            if new:
                with tempfile.TemporaryDirectory(dir=self.data) as temp:
                    part=self.root/(key+'.partial')
                    try:
                        if not job.host:write_archive(part,cipher,key,snapshots(self.data,self.security,Path(temp)))
                        else:
                            with self.connection(h) as client:write_archive(part,cipher,key,export_files(client))
                            ensure(self.get(job.host)['revision']==h['revision'])
                        count=read_archive(part,cipher,key)
                        expected=sha(part)
                        ensure(not os.path.lexists(path))
                        part.rename(path)
                    finally:part.unlink(missing_ok=True)
                with self.db() as c:
                    c.execute("update archive_log set state='ready',bytes=?,files=?,sha=?,checked=? where id=?",
                              (path.stat().st_size,count,expected,int(time.time()),key))
            else:
                ensure(not path.is_symlink() and sha(path)==old['sha'])
                read_archive(path,cipher,key)
            with self.db() as c:
                c.execute("update archive_log set checked=?,state='ready',note='' where id=?",(int(time.time()),key))
            if job.kind in ('exercise','restore') or exercise:
                with tempfile.TemporaryDirectory(dir=self.data) as folder:
                    stage=Path(folder)/'restored'
                    stage.mkdir(mode=0o700)
                    read_archive(path,cipher,key,stage)
                    if not job.host:validate_sqlite(stage)
                    result=''
                    if job.kind=='restore':
                        result='recover-'+key+'-'+secrets.token_hex(4)
                        stage.rename(self.data/result)
                    with self.db() as c:
                        c.execute("update archive_log set tested=?,restored=coalesce(nullif(?,''),restored) where id=?",
                                  (int(time.time()),result,key))
            self.log('容灾备份 · '+job.kind,key)
            return dict(id=key,ok=True)
        except HTTPException:raise
        except Exception:
            if tracked:
                with self.db() as c:
                    c.execute("update archive_log set state='failed',note=? where id=?",
                        ('请检查目录、权限、容量、密钥与文件完整性',key))
            self.log('容灾任务失败',key)
            raise HTTPException(409,'未完成，检查存储、授权、密钥和归档完整性')
        finally:self.lock.release()


    def tick(self,now):
        if self.lock.locked():return
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            day=now.date().isoformat()
            r=c.execute("select * from archive_plan where enabled=1 and hour=? and last_day<>? order by host limit 1",
                        (now.hour,day)).fetchone()
            if not r:return
            c.execute("update archive_plan set last_day=? where host=?",(day,r['host']))
        host=r['host']
        try:
            if r['source']!=(SOURCE if host else '') or self.source(host)['revision']!=r['host_version']:
                raise ValueError()
        except (ValueError,HTTPException):
            with self.db() as c:c.execute("update archive_plan set enabled=0,revision=revision+1 where host=? and revision=?",(host,r['revision']))
            self.log('自动备份已暂停 · 来源变更',str(host))
            return
        self.run(Action(kind='backup',host=host,confirm=True),bool(r['exercise']),r['host_version'])

    async def scheduler(self):
        while True:
            await asyncio.sleep(30)
            try:await asyncio.to_thread(self.tick,datetime.now(CST))
            except Exception:continue

    def register(self,app,auth):
        @app.get('/api/recovery')
        def status(page:int=0,key=Depends(auth)):
            if not 0<=page<10000000:raise HTTPException(422,'页码错误')
            with self.db() as c:
                rows=[dict(r) for r in c.execute('select * from archive_log order by rowid desc limit 21 offset ?',(page*20,))]
                plans=[dict(r) for r in c.execute('select host,hour,enabled,exercise,revision,last_day from archive_plan')]
            return dict(items=rows[:20],more=len(rows)>20,plans=plans,busy=self.lock.locked(),
                        source=SOURCE if export_ready() else '',key=(self.data/'backup.key').is_file())

        @app.post('/api/recovery')
        def perform(body:Action,key=Depends(auth)):return self.run(body)

        @app.put('/api/recovery')
        def plan(body:Policy,key=Depends(auth)):
            revision=self.source(body.host)['revision'] if body.enabled else -1
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                old=c.execute('select revision,last_day from archive_plan where host=?',(body.host,)).fetchone()
                if body.revision!=(old['revision'] if old else 0):raise HTTPException(409,'计划已更新，请刷新')
                c.execute('insert or replace into archive_plan values(?,?,?,?,?,?,?,?)',
                          (body.host,body.hour,body.revision+1,body.enabled,old['last_day'] if old else '',revision,body.exercise,SOURCE if body.host else ''))
            self.log('更新自动备份计划',str(body.host))
            return dict(ok=True)

def offline():
    import argparse
    parser=argparse.ArgumentParser(description='解密到一个新的本地目录，需独立保管的 backup.key')
    parser.add_argument('archive',type=Path)
    parser.add_argument('keyfile',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    dest=args.destination
    ensure(not os.path.lexists(dest) and args.archive.suffix=='.abv')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/'content'
        out.mkdir(mode=0o700)
        n=read_archive(args.archive,Fernet(args.keyfile.read_bytes()),args.archive.stem,out)
        if (out/'community.sqlite').is_file():validate_sqlite(out)
        ensure(not os.path.lexists(dest))
        out.rename(dest)
    print('OK',n,'files')

if __name__=='__main__':offline()
