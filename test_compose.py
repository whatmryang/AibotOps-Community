"""只针对本地 Compose 演示实例。使用临时数据卷，禁止指向业务环境。"""
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
import json,os,time
open_local=build_opener(ProxyHandler({})).open
url='http://127.0.0.1:'+str(int(os.getenv('CE_PORT','8180')))
demo='http://127.0.0.1:'+str(int(os.getenv('CE_WAF_PORT','8188')))
assert os.getenv('CE_TEST_DEMO')=='1', '只可在无业务的本地示例环境运行'
headers={'Origin':url,'Content-Type':'application/json'}
def request(path,payload=None,status=200,site=url,verb=None):
    data=None if payload is None else json.dumps(payload).encode()
    h=headers if site==url else {}
    try:
        with open_local(Request(site+path,data=data,headers=h,method=verb),timeout=8) as r:
            assert r.status==status,(path,r.status,status)
            return json.loads(r.read()) if site==url and path.startswith('/api/') else r.read()
    except HTTPError as err:
        assert err.code==status,(path,err.code,status)

def hit(path,status=200):
    content=request(path,site=demo,status=status)
    if status==200:assert b'AibotOps Community' in content

assert b'AibotOps' in request('/')
request('/api/security',status=401)
request('/api/login',{'secret':'incorrect'},401)
headers['Authorization']='Bearer '+request('/api/login',{'secret':os.environ['CE_ADMIN_SECRET']})['access']
assert request('/api/status')['edition']=='community'
assert request('/api/security')['connected']
assert request('/api/security?category=%E7%99%BB%E5%BD%95')['events']
assert not request('/api/status')['hosts']
policy='/api/security/policy'
request(policy,dict(networks=['bad-ip']),422)
request(policy,dict(mode='monitor',paths=['/review-only']))
hit('/review-only?secret=ignore-this')
j=request('/api/security?category=WAF')
assert j['events'][0]['action']=='仅记录' and 'ignore-this' not in str(j)
request(policy,dict(mode='block',paths=['/review-only'],per_minute=0))
hit('/welcome')
hit('/review-only',403)
hit('/review-only/test',403)
hit('/.env',403)
j=request('/api/security?category=WAF&pending=true')
r=next(x for x in j['events'] if x['reason']=='路径限制' and x['action']=='已拦截')
assert r['total']>=2
request('/api/security/events/'+str(r['id'])+'/resolve',{})
assert r['id'] not in [e['id'] for e in request('/api/security?pending=true')['events']]
request(policy,dict(networks=[r['src']],mode='block',per_minute=0))
hit('/welcome',403)
request(policy,dict(mode='block',per_minute=1))
for _ in range(3):
    try:hit('/welcome',403);break
    except AssertionError:pass
else:raise AssertionError('rate policy')
request(policy,dict(mode='monitor'))
hit('/welcome')
request('/api/logout',{})
request('/api/security',status=401)
print('PASS compose: login / security / observation / enforced paths / IP / rate / redaction / ack / reset')

