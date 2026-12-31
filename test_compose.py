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
assert request('/api/health')=={'ok':True,'version':'0.3.0'}
request('/api/deliveries',status=401)
request('/api/audit',status=401)
request('/api/security',status=401)
request('/api/login',{'secret':'incorrect'},401)
headers['Authorization']='Bearer '+request('/api/login',{'secret':os.environ['CE_ADMIN_SECRET']})['access']
assert request('/api/status')['edition']=='community'
assert [x['kind'] for x in request('/api/deliveries')['channels']]==['feishu','wecom','dingtalk']
assert request('/api/security')['connected']
assert request('/api/security?category=%E7%99%BB%E5%BD%95')['events']
assert not request('/api/status')['hosts']
policy='/api/security/policy'
def save(p,status=200):
    return request(policy,dict(revision=request('/api/security')['revision'],policy=p),status)
save(dict(networks=['bad-ip']),422)
base=save(dict(mode='monitor',paths=['/review-only']))
assert save(dict(mode='monitor',paths=['/review-only']))==base
hit('/review-only?secret=ignore-this')
j=request('/api/security?category=WAF')
assert j['events'][0]['action']=='仅记录' and 'ignore-this' not in str(j)
block=save(dict(mode='block',paths=['/review-only'],per_minute=0))
assert request('/api/security')['previous']['mode']=='monitor'
request(policy,dict(**base,policy={}),409)
request('/api/security/rollback',base,409)
request('/api/security/rollback',block)
assert request('/api/security')['policy']['mode']=='monitor'
hit('/review-only')
save(dict(mode='block',paths=['/review-only'],per_minute=0))
hit('/welcome')
hit('/review-only',403)
hit('/review-only/test',403)
hit('/.env',403)
j=request('/api/security?category=WAF&pending=true')
r=next(x for x in j['events'] if x['reason']=='路径限制' and x['action']=='已拦截')
assert r['total']>=2
assert j['heartbeat'] and j['changed']
assert request('/api/security?q=nothing-found-here')['events']==[]
ack='/api/security/events/'+str(r['id'])+'/resolve'
request(ack,{'total':r['total']-1},409)
request(ack,{'total':r['total']})
request(ack,{'total':r['total']},409)
assert r['id'] not in [e['id'] for e in request('/api/security?pending=true')['events']]
save(dict(networks=[r['src']],mode='block',per_minute=0))
hit('/welcome',403)
save(dict(mode='block',per_minute=1))
for _ in range(3):
    try:hit('/welcome',403);break
    except AssertionError:pass
else:raise AssertionError('rate policy')
save(dict(mode='monitor'))
assert request('/api/audit?q=waf')['items']
hit('/welcome')
request('/api/logout',{})
request('/api/security',status=401)
print('PASS compose: readiness, login, audit, observation, paths, IP, rate, redaction, ack conflicts, policy rollback, reset')

