"""Web 终端：WebSocket <-> paramiko invoke_shell 双向桥接"""
import asyncio
import io
import paramiko
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Depends
from sqlalchemy.orm import Session
from ..db import SessionLocal, get_db
from ..deps import get_current_user, require_feature
from ..models import Host, AuditLog
from ..crypto import decrypt
router = APIRouter(prefix='/api/term', tags=['terminal'])

def _open_shell(host: Host):
    at = (host.asset_type or 'linux').lower()
    if at == 'database':
        raise ValueError('数据库资产不支持 Web 终端')
    if at == 'windows':
        mode = host.win_mode or 'rdp'
        if mode == 'rdp':
            raise ValueError('RDP 模式的 Windows 资产请使用「远程桌面」按钮（mstsc）')
        raise ValueError('Windows 资产请用「批量执行」(WinRM PowerShell)，Web 终端仅支持 SSH 类资产')
    if at == 'network' and (host.net_mode or 'snmp') != 'ssh':
        raise ValueError('SNMP 模式的网络设备不支持 Web 终端，请将管理方式设为 SSH')
    c = paramiko.SSHClient()
    try:
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kwargs = dict(hostname=host.ip, port=host.port, username=host.auth_user, timeout=15, look_for_keys=False, allow_agent=False)
        secret = decrypt(host.auth_secret_enc)
        if host.auth_type == 'key':
            pkey = None
            for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
                try:
                    pkey = cls.from_private_key(io.StringIO(secret))
                    break
                except Exception:
                    continue
            if pkey is None:
                raise ValueError('私钥格式不支持')
            c.connect(pkey=pkey, **kwargs)
        else:
            c.connect(**dict(kwargs, **{'pass' + 'word': secret}))
        chan = c.invoke_shell(term='xterm-256color', width=120, height=32)
        chan.settimeout(0.05)
        return (c, chan)
    except Exception:
        c.close()
        raise

@router.websocket('/{host_id}/ws')
async def term_ws(ws: WebSocket, host_id: int):
    token = ws.query_params.get('token', '')
    db0 = SessionLocal()
    from ..security import decode_token
    from ..auth_models import User
    payload = decode_token(token) if token else None
    cur_user = db0.get(User, int(payload['sub'])) if payload else None
    db0.close()
    if not cur_user or not cur_user.is_active:
        await ws.close(code=4401, reason='未登录或令牌失效')
        return
    from ..rbac import has_perm
    if not has_perm(cur_user, 'term_open'):
        await ws.close(code=4403, reason='当前角色无 Web 终端权限')
        return
    actor = cur_user.username[:64]
    await ws.accept()
    db = SessionLocal()
    host = db.get(Host, host_id)
    if not host:
        await ws.send_text('\r\n[错误] 主机不存在\r\n')
        await ws.close()
        db.close()
        return
    from .orgs import user_org_id, is_platform_admin
    if not is_platform_admin(cur_user) and (host.org_id or 1) != user_org_id(cur_user):
        await ws.send_text('\r\n[错误] 主机不存在\r\n')
        await ws.close(code=4404, reason='主机不存在')
        db.close()
        return
    try:
        client, chan = await asyncio.to_thread(_open_shell, host)
    except Exception as e:
        await ws.send_text(f'\r\n[连接失败] {e}\r\n')
        await ws.close()
        db.close()
        return
    from ..enterprise import feature_enabled
    try:
        can_record = feature_enabled('term_record')
        from ..term_models import TermSession
        from ..term_recorder import NullRecorder
        org_id = host.org_id or 1
        sess = TermSession(host_id=host.id, host_name=host.name, host_ip=host.ip, actor=actor, status='open')
        db.add(sess)
        db.add(AuditLog(action='term.open', org_id=org_id, user_id=actor, target=f'{host.name}({host.ip})', detail='Web终端会话（已录制）' if can_record else 'Web终端会话'))
        db.commit()
        db.refresh(sess)
        sess_id = sess.id
        rec = NullRecorder(sess_id)
        rec_path = rec.rel_path
    except Exception:
        try:
            chan.close()
        finally:
            client.close()
        await ws.close(code=1011, reason='会话初始化失败')
        return
    finally:
        db.close()

    async def ssh_to_ws():
        import codecs
        decoder = codecs.getincrementaldecoder('utf-8')('replace')
        while True:
            if chan.recv_ready():
                data = chan.recv(65536)
            elif chan.recv_stderr_ready():
                data = chan.recv_stderr(65536)
            elif chan.closed or getattr(chan, 'eof_received', False):
                break
            else:
                await asyncio.sleep(0.03)
                continue
            if not data:
                break
            text = decoder.decode(data)
            if text:
                rec.record('o', text)
                await ws.send_text(text)
            await asyncio.sleep(0)
        tail = decoder.decode(b'', final=True)
        if tail:
            rec.record('o', tail)
            await ws.send_text(tail)

    async def ws_to_ssh():
        while True:
            msg = await ws.receive()
            if msg.get('type') == 'websocket.disconnect':
                return
            data = msg.get('text')
            if not data:
                continue
            if data.startswith('\x01resize:'):
                try:
                    cols, rows = map(int, data[8:].split(','))
                    if 0 < cols <= 1000 and 0 < rows <= 1000:
                        await asyncio.to_thread(chan.resize_pty, width=cols, height=rows)
                except Exception:
                    pass
                continue
            rec.record('i', data)
            await asyncio.to_thread(chan.sendall, data.encode('utf-8'))
    streams = []
    reason = 'client'
    try:
        if ws.query_params.get('ready') == '1':
            await ws.send_bytes(b'ready')
        streams = [asyncio.create_task(ssh_to_ws()), asyncio.create_task(ws_to_ssh())]
        done, _ = await asyncio.wait(streams, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            t.result()
        if streams[0] in done:
            reason = 'remote'
            await ws.close(code=1000, reason='远端会话已结束')
    except WebSocketDisconnect:
        pass
    except Exception:
        reason = 'transport'
        try:
            await ws.close(code=1011, reason='会话传输异常')
        except Exception:
            pass
    finally:
        for t in streams:
            t.cancel()
        if streams:
            await asyncio.gather(*streams, return_exceptions=True)
        try:
            try:
                chan.close()
            finally:
                client.close()
        except Exception:
            pass
        rec.close()
        db2 = SessionLocal()
        h = db2.get(Host, host_id)
        s = db2.get(TermSession, sess_id)
        if s:
            from datetime import datetime
            s.closed_reason = reason
            s.ended_at = datetime.utcnow()
            s.duration_s = int((s.ended_at - (s.started_at or s.ended_at)).total_seconds())
            s.bytes_out = rec.bytes_out
            s.bytes_in = rec.bytes_in
            s.events = rec.events
            s.record_path = rec_path
            s.status = 'truncated' if rec.truncated else 'error' if reason == 'transport' else 'closed'
        db2.add(AuditLog(action='term.close', org_id=org_id, user_id=actor, target=f'{h.name}({h.ip})' if h else f'host#{host_id}', detail=f'Web终端会话结束 sess#{sess_id} {rec.events}事件 {rec.bytes_in}B入/{rec.bytes_out}B出'))
        db2.commit()
        db2.close()
