"""Local-only tests. All external services are mocked."""
import base64,os,secrets,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
import httpx
sys.path.insert(0,str(Path(__file__).resolve().parent/'backend'))
with tempfile.TemporaryDirectory() as tmp:
    url="http://127.0.0.1:8180"
    os.environ.update(CE_ORIGIN=url,CE_DATA=tmp,CE_ADMIN_SECRET=secrets.token_hex(30),
        CE_SECURITY_DIR=tmp+'/security',CE_VAULT=tmp+'/backup',CE_EXPERT_ENABLED='1',
        CE_FEISHU='',CE_DINGTALK='',CE_WECOM='',CE_MODEL='',CE_MODEL_KEY='',CE_MODEL_URL='')
    import main,registration as reg,expert
    signer=Ed25519PrivateKey.generate()
    reg.PUBLIC_KEY=signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
    calls=[]
    def issue(action,claim):
        calls.append((action,claim))
        if action=='withdraw':return {'withdrawn':True}
        return {"code":"JYCE1-"+base64.urlsafe_b64encode(signer.sign(b"jyops:ce:v1:"+claim.encode())).decode().rstrip("=")}
    with patch('httpx.post',side_effect=AssertionError("unexpected network")),TestClient(main.app,base_url=url,headers={'origin':url}) as c:
        def login():
            c.headers['authorization']='Bearer '+c.post('/api/login',json={'secret':main.ADMIN}).json()['access']
        req=dict(accepted=True,notice=reg.NOTICE)
        register='/api/community/enroll'
        api='/api/expert/'
        assert c.get('/api/community').status_code==401 and c.post(register,json=req).status_code==401
        assert c.get('/api/expert').status_code==401
        login()
        assert not c.get('/api/community').json()['started']
        assert c.get('/api/status').json()['limit']==30
        assert c.post(register,json=req|dict(accepted=False)).status_code==422
        assert c.post(register,json=req|dict(hostname='private')).status_code==422
        with patch.object(reg,'submit',return_value={'code':'JYCE1-'+'A'*86}):
            assert c.post(register,json=req).status_code==502
            assert not c.get('/api/community').json()['confirmed']
        with patch.object(reg,'submit',side_effect=issue):
            assert c.post(register,json=req).json()['confirmed']
            assert c.post(register,json=req).json()['confirmed'] and len(calls)==1
            assert not reg.verify((Path(tmp)/'community-registration.code').read_text(),'other-claim')
            assert c.get('/api/community').json()['confirmed'] and len(calls)==1
            assert not c.post('/api/community/withdraw',json=req).json()['started']
            assert calls[0][1]==calls[1][1] and c.get('/api/status').json()['limit']==30
        draft=dict(name='测试',service='database',detail='业务查询偶尔出现超时',contact='test@example.invalid')
        assert len(c.get('/api/expert').json()['items'])==9
        for data in [dict(detail='secret:example'),dict(detail='IP 192.0.2.1'),dict(log='private'),dict(service='bad')]:
            assert c.post(api+'preview',json=draft|data).status_code==422
        def prepare():
            r=c.post(api+'preview',json=draft).json()
            assert set(r['preview'])=={'name','message','contact','page'}
            return dict(draft=draft,consent=True,ticket=r['ticket'])
        def send(data):return c.post(api+'confirm',json=data)
        body=prepare()
        assert send(body|dict(consent=False)).status_code==422
        assert send(body|dict(draft=draft|dict(contact='other'))).status_code==409
        for status,res,expected in [(200,{'ok':True},'received'),(502,{'ok':False,'error':'咨询已记下，但暂时没有送到飞书'},'recorded'),(429,{},'limited'),(502,{},'unknown'),(400,{},'rejected')]:
            login()
            body=prepare()
            with patch.object(expert,'post_quote',return_value=httpx.Response(status,json=res)) as post:
                assert send(body).json()['state']==expected
                assert send(body).status_code==409 and post.call_count==1
                assert send(prepare()).status_code==429
                assert set(post.call_args.args[0])=={'name','message','contact','page'}
        audit=c.get('/api/audit').text
        assert draft['contact'] not in audit and draft['detail'] not in audit and calls[0][1] not in audit
        with patch.dict(os.environ,CE_EXPERT_ENABLED='0'):
            assert c.post(api+'preview',json=draft).status_code==403
    print("PASS opt-in licensing, offline verification, idempotence, revocation, consent, privacy, quote outcomes")
