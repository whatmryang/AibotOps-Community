"""Isolated recovery flow. No SSH, files outside temp, user keys or outbound messages."""
import io,os,secrets,sqlite3,sys,tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch,MagicMock
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parent/'backend'))

with tempfile.TemporaryDirectory() as t:
    root=Path(t).resolve()
    url='http://127.0.0.1:8180'
    os.environ.update(CE_ORIGIN=url,CE_ADMIN_SECRET=secrets.token_hex(32),CE_DATA=str(root),
        CE_SECURITY_DIR=str(root/'security'),CE_VAULT=str(root/'backups'),CE_EXPORT_DIR='/srv/demo',
        CE_FEISHU='',CE_DINGTALK='',CE_WECOM='',CE_MODEL='',CE_MODEL_URL='',CE_MODEL_KEY='')
    import main,recovery as v
    with TestClient(main.app,base_url=url,headers={'origin':url}) as c:
        api='/api/recovery'
        assert c.get(api).status_code==401
        assert c.post(api,json={}).status_code==401
        c.headers['authorization']='Bearer '+c.post('/api/login',json={'secret':main.ADMIN}).json()['access']
        def req(kind,host=0,point='',code=200,**updates):
            data=dict(kind=kind,host=host,point=point,confirm=True)
            r=c.post(api,json=data|updates)
            assert r.status_code==code,r.text
            return r.json()
        def items():return c.get(api).json()['items']
        req('backup',code=422,confirm=False)
        req('backup',code=422,path='/')
        req('restore',point='../',code=422)
        key=req('backup')['id']
        req('exercise',point=key)
        assert not list(root.glob("recover-*"))
        req('restore',point=key)
        dest=root/items()[0]['restored']
        assert dest.name.startswith('recover-')
        v.validate_sqlite(dest)
        req('verify',point=key)
        assert items()[0]['tested'] and items()[0]['files']==2
        with patch.object(sys,'argv',['recovery.py',str(main.vault.root/(key+'.abv')),str(root/'backup.key'),str(root/'offline')]):
            v.offline()
            v.validate_sqlite(root/'offline')
        print('PASS encrypted SQLite pair, offline recovery, isolated restore and exercise')
        f=main.vault.root/(key+'.abv')
        orig=f.read_bytes()
        f.write_bytes(orig[:-1])
        req('restore',point=key,code=409)
        assert len(list(root.glob('recover-*')))==1
        f.write_bytes(orig)
        req('verify',point=key)
        plan=dict(host=0,hour=3,revision=0,enabled=True,exercise=True)
        assert c.put(api,json=plan).status_code==200 and c.put(api,json=plan).status_code==409
        for _ in range(2):main.vault.tick(datetime(2027,1,2,3,tzinfo=v.CST))
        assert len(items())==2 and items()[0]['tested']
        print('PASS corruption blocked, plan conflicts, single run and auto exercise')
        h=dict(name='备份演示',username='ops',identity='test',threshold=90,address='demo.invalid',port=22)
        assert c.post('/api/hosts',json=h).status_code==200
        testfile=root/'fixture'
        with testfile.open('wb') as out:
            for i in range(51):out.write(secrets.token_bytes(1024*1024))
        def sources(client):
            with testfile.open('rb') as stream:yield 'files/example.bin',testfile.stat().st_size,stream
        with patch.object(main.vault,'connection',return_value=MagicMock()),patch.object(v,'export_files',side_effect=sources):
            large=req('backup',host=1)['id']
            req('restore',host=1,point=large)
            assert v.sha(root/items()[0]['restored']/'files/example.bin')==v.sha(testfile)
            assert items()[0]['bytes']>50*1024*1024
        for name in ('../a','/absolute','a/../file','./','a\\b'):
            try:v.name_ok(name)
            except ValueError:continue
            raise AssertionError('bad name')
        print('PASS 51 MiB source, full encrypted round trip, digest and path guard')
