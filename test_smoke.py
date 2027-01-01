"""仅本机回环，临时 SSH 测试端实现固定响应，不启动系统 shell。"""
import os,sys,tempfile,secrets,socket,threading,time,io
from pathlib import Path
from unittest.mock import patch,MagicMock
from fastapi.testclient import TestClient
import paramiko
sys.path.insert(0,str(Path(__file__).resolve().parent/'backend'))
origin='http://127.0.0.1:8180'
def standin(folder):
    server=paramiko.RSAKey.generate(2048)
    client=paramiko.RSAKey.generate(2048)
    client.write_private_key_file(str(folder/'demo'))
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    sock.listen()
    port=sock.getsockname()[1]
    (folder/'known_hosts').write_text(f'[127.0.0.1]:{port} {server.get_name()} {server.get_base64()}\n')
    class SSH(paramiko.ServerInterface):
        def check_auth_publickey(self,u,k):
            return paramiko.AUTH_SUCCESSFUL if u=='ops' and k==client else paramiko.AUTH_FAILED
        def get_allowed_auths(self,u):return 'publickey'
        def check_channel_request(self,k,i):return paramiko.OPEN_SUCCEEDED
        def check_channel_pty_request(self,*a):return True
        def check_channel_shell_request(self,ch):
            def run():
                ch.settimeout(4)
                ch.sendall(b'LAB>')
                ch.sendall(ch.recv(40))
                # Let the client close after it receives the echo.
                ch.recv(40)
            threading.Thread(target=run,daemon=True).start()
            return True
        def check_channel_exec_request(self,ch,cmd):
            def run():
                ch.sendall(b'100 80\n200 120\n@MEM 34.2 8192\n@DISK 92 41300\n')
                ch.send_exit_status(0)
                ch.shutdown_write()
            threading.Thread(target=run,daemon=True).start()
            return True
    def serve():
        with sock:
            for _ in range(2):
                with paramiko.Transport(sock.accept()[0]) as t:
                    t.add_server_key(server)
                    t.start_server(server=SSH())
                    ch=t.accept(5)
                    # Keep the server transport alive until the client completes channel shutdown.
                    deadline=time.monotonic()+6
                    while t.is_active() and time.monotonic()<deadline:time.sleep(.03)
    threading.Thread(target=serve,daemon=True).start()
    return port

with tempfile.TemporaryDirectory() as temp:
    folder=Path(temp)
    admin=secrets.token_urlsafe(36)
    os.environ.update(CE_DATA=temp,CE_KEYS=temp,CE_SECURITY_DIR=temp,CE_ADMIN_SECRET=admin,CE_ORIGIN=origin,CE_FEISHU='',CE_MODEL_URL='',CE_MODEL_KEY='',CE_MODEL='')
    import main,delivery,httpx
    from urllib.parse import parse_qs,urlsplit
    # Do not start workers with any inherited notification settings.
    main.bots.update({k:delivery.Bot(k,'') for k in delivery.NAMES})
    port=standin(folder)
    host=dict(name='测试',username='ops',address='127.0.0.1',port=port,identity='demo',threshold=90)
    with TestClient(main.app,base_url=origin,headers={'origin':origin}) as c:
        assert c.get('/api/status').status_code==401
        assert c.get('/api/deliveries').status_code==401
        assert c.post('/api/deliveries/test/wecom').status_code==401
        assert c.post('/api/deliveries/1/resend',json={'attempts':1}).status_code==401
        assert c.post('/api/login',json={'secret':admin},headers={'origin':'https://example.invalid'}).status_code==403
        key=c.post('/api/login',json={'secret':admin}).json()['access']
        c.headers['Authorization']='Bearer '+key
        assert c.post('/api/hosts',json=host|{'identity':'../id'}).status_code==422
        for i in range(3):
            assert c.post('/api/hosts',json=host|{'port':port if i==0 else i+100}).status_code==200
        for i in range(27):
            kind=('windows','database','network')[i%3]
            assert c.post('/api/hosts',json=host|{'kind':kind,'port':201+i}).status_code==200
        assert c.get('/api/status').json()['limit']==30
        assert c.post('/api/hosts',json=host|{'port':104}).status_code==409
        with patch.object(main.socket,'create_connection') as tcp:
            assert c.post('/api/hosts/4/sample').json()['state']=='正常' and tcp.called
        for i in range(4,31):assert c.delete('/api/hosts/'+str(i)).status_code==200
        print('PASS 30 mixed assets, 31 refused and TCP availability')
        assert c.get('/api/orgs').status_code==404
        assert c.post('/api/deliveries/test/wecom').status_code==409
        base='/api/deliveries'
        fake={'feishu':delivery.Bot('feishu','https://open.feishu.cn/open-apis/bot/v2/hook/demo-marker','example-key'),
              'wecom':delivery.Bot('wecom','https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=demo-marker'),
              'dingtalk':delivery.Bot('dingtalk','https://oapi.dingtalk.com/robot/send?access_token=demo-marker','example-key')}
        def items(q=''):
            r=c.get(base+q)
            assert r.status_code==200 and not any(x in r.text for x in ('demo-marker','example-key','destination','private_marker'))
            return r.json()['items']
        with patch.dict(main.bots,fake),patch.object(httpx,'post') as post:
            assert delivery.send(delivery.Bot('wecom',fake['wecom'].url+'&key=bad'),'x')[0]
            assert delivery.send(delivery.Bot('dingtalk','https://example.invalid/'),'x')[0]
            assert not post.called
            assert c.post('/api/hosts/1/sample').json()['state']=='磁盘超限'
            h=c.get('/api/status').json()['hosts'][0]
            assert h['facts']==dict(cpu=60,mem=34.2,disk=92)
            with patch.object(main,'read_metrics',return_value=h['facts']):
                c.post('/api/hosts/1/sample')
                assert len(items())==3 and not post.called
            post.return_value=httpx.Response(200,json={'code':0})
            delivery.dispatch(main.db,fake['feishu'])
            body=post.call_args.kwargs['json']
            assert body['msg_type']=='text' and '磁盘超限' in body['content']['text']
            assert body['sign']==delivery.signature(body['timestamp']+'\nexample-key','')
            post.return_value=httpx.Response(200,json={'errcode':0})
            delivery.dispatch(main.db,fake['dingtalk'])
            params=parse_qs(urlsplit(post.call_args.args[0]).query)
            assert params['sign']==[delivery.signature('example-key',params['timestamp'][0]+'\nexample-key')]
            assert not post.call_args.kwargs['follow_redirects'] and not post.call_args.kwargs['trust_env']
            post.return_value=httpx.Response(200,json={'errcode':40001,'errmsg':'private_marker'})
            for delay in (60,300,900,None):
                delivery.dispatch(main.db,fake['wecom'])
                r=items('?kind=wecom')[0]
                if delay:
                    assert r['status']=='retry' and r['due']-r['updated']==delay
                    with main.db() as db:db.execute('UPDATE deliveries SET due=0 WHERE status="retry"')
            assert post.call_args.kwargs['json']['msgtype']=='text'
            assert r['can_resend'] and r['attempts']==4 and len(items('?status=sent'))==2
            path=base+'/'+str(r['id'])+'/resend'
            assert c.post(path,json={'attempts':3}).status_code==409
            assert c.post(path,json={'attempts':4}).status_code==200
            assert c.post(path,json={'attempts':4}).status_code==409
            post.return_value=httpx.Response(200,json={'errcode':0})
            delivery.dispatch(main.db,fake['wecom'])
            assert len(items('?status=sent'))==3 and post.call_count==7
            with patch.object(main,'read_metrics',return_value=dict(cpu=33,mem=14,disk=30)):
                c.post('/api/hosts/1/sample')
                assert len(items('?status=queued'))==3 and items()[0]['state']=='正常'
            post.side_effect=httpx.TimeoutException('private_marker')
            delivery.dispatch(main.db,fake['wecom'])
            assert len(items('?status=retry'))==1
            with patch.object(main,'read_metrics',return_value=h['facts']):main.sample(1)
            assert len(items('?status=obsolete'))==3
            assert c.post(base+'/test/wecom').status_code==200
            assert c.post(base+'/test/wecom').status_code==429
            delivery.dispatch(main.db,delivery.Bot('wecom',fake['wecom'].url+'-new'))
            assert len(items('?status=obsolete'))==4 and post.call_count==8
            with main.db() as db:
                db.execute("UPDATE deliveries SET status='sending' WHERE status='queued'")
                delivery.init(db)
            assert items('?status=failed') and '未知' in items('?status=failed')[0]['error']
            print('PASS three channels, signature fields, dedup, partial rejection, 3 retries, manual resend, recovery, obsolete jobs, redaction and restart')
        assert c.post('/api/hosts/1/explain').status_code==409
        with patch.object(main,'URL','https://example.invalid/chat'),patch.object(main,'MODEL','mock'),patch.object(main,'APIKEY','mock'),patch.object(main.httpx,'post') as p:
            p.return_value.json.return_value={'choices':[{'message':{'content':'正常'}}]}
            assert c.post('/api/hosts/1/explain').json()['text']=='正常'
            assert not any(v in str(p.call_args.kwargs['json']) for v in ('127.0.0.1','ops','demo','测试'))
        with c.websocket_connect('/api/terminal/1',headers={'Origin':origin,'Host':'127.0.0.1:8180'}) as ws:
            ws.send_text(key)
            assert ws.receive_bytes()==b'LAB>'
            ws.send_json({'input':'ok'})
            assert ws.receive_bytes()==b'ok'
            ws.send_json({'input':'done'})
        assert '终端连接' in c.get('/api/status').text
        def first():return c.get('/api/status').json()['hosts'][0]
        with patch.object(main,'read_metrics',return_value=h['facts']):
            for _ in range(61):main.sample(1,'自动')
        with patch.object(main,'read_metrics',side_effect=TimeoutError('private_marker')):
            c.post('/api/hosts/1/sample')
        recent=first()['samples']
        assert len(recent)==60 and 'private_marker' not in str(recent)
        assert recent[1]['source']=='自动' and recent[0]['source']=='手动'
        assert not recent[0]['facts'] and '超时' in recent[0]['hint']
        with main.db() as db:db.execute('UPDATE hosts SET ts=ts-181,facts=? WHERE id=1',(main.json.dumps(h['facts']),))
        assert first()['stale']
        with patch.object(main,'URL','https://example.invalid'),patch.object(main,'MODEL','mock'),patch.object(main,'APIKEY','mock'),patch.object(main.httpx,'post') as ai:
            assert c.post('/api/hosts/1/explain').status_code==409 and not ai.called
        for i in range(45):main.log('分页',str(i))
        page=c.get('/api/audit',params={'q':'分页'}).json()
        older=c.get('/api/audit',params={'q':'分页','before':page['before']}).json()
        assert [int(r['target']) for r in page['items']+older['items']]==list(reversed(range(45)))
        assert older['before']==0
        incident=next(e for e in c.get('/api/security').json()['events'] if e['reason']=='磁盘超限')
        assert incident['host_id']==1
        path='/api/security/events/'+str(incident['id'])+'/resolve'
        assert c.post(path,json=dict(total=incident['total'],note='完成复核')).status_code==200
        assert c.get('/api/security',params={'q':'完成复核'}).json()['events'][0]['resolved']
        edit=host|dict(revision=first()['revision'],threshold=75)
        assert c.put('/api/hosts/1',json=edit).status_code==200
        assert c.put('/api/hosts/1',json=edit).status_code==409
        assert first()['state']=='未采集' and first()['samples'][0]['threshold']==90
        edit['revision']=first()['revision']
        assert c.put('/api/hosts/1',json=edit|dict(port=101)).status_code==409
        assert len(first()['samples'])==60
        new=c.put('/api/hosts/1',json=edit|dict(port=103)).json()['id']
        assert new!=1 and not c.get('/api/status').json()['hosts'][-1]['samples']
        with patch.object(main,'read_metrics',return_value=h['facts']):main.sample(new)
        assert c.delete('/api/hosts/'+str(new)).status_code==200
        with main.db() as db:assert not db.execute('SELECT 1 FROM samples').fetchone()
        assert c.post('/api/logout').status_code==200 and c.get('/api/status').status_code==401
        print('OK auth, host cap, edit conflicts, sample history, alert recovery, stale AI guard, SSH+WS, audit, incident notes, logout')

    # Exercise real lifespan workers with all outbound sends replaced, even on startup.
    def receipt(url, **kwargs):
        if 'qyapi.weixin' in url:
            return httpx.Response(403, json={'errmsg':'private_marker'})
        return httpx.Response(200, json={'code':0,'errcode':0})

    with patch.dict(main.bots,fake),patch.object(httpx,'post',side_effect=receipt) as post:
        with main.db() as db:
            db.execute('DELETE FROM deliveries')
            delivery.enqueue(db, fake.values(), None, '这是一条测试消息', int(time.time()))
        with TestClient(main.app,base_url=origin,headers={'origin':origin}) as c:
            token=c.post('/api/login',json={'secret':admin}).json()['access']
            c.headers['Authorization']='Bearer '+token
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                rows=items()
                if len(rows)==3 and all(r['status'] in ('sent','failed') for r in rows):break
                time.sleep(.05)
            assert {r['kind']:r['status'] for r in rows}=={'feishu':'sent','wecom':'failed','dingtalk':'sent'}
            assert post.call_count==3
            print('PASS durable queue on restart and independent background workers')

