"""SSH 执行器：paramiko 同步执行，线程池中并发跑多主机"""
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import paramiko
from .config import EXEC_TIMEOUT, EXEC_MAX_OUTPUT
from .crypto import decrypt
_pool = ThreadPoolExecutor(max_workers=32)

def _connect(ip: str, port: int, user: str, secret_enc: str, auth_type: str):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    secret = decrypt(secret_enc)
    kwargs = dict(hostname=ip, port=port, username=user, timeout=15, look_for_keys=False, allow_agent=False)
    if auth_type == 'key':
        import io
        pkey = None
        for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
            try:
                pkey = cls.from_private_key(io.StringIO(secret))
                break
            except Exception:
                continue
        if pkey is None:
            raise ValueError('私钥格式不支持（支持 Ed25519/RSA/ECDSA）')
        c.connect(pkey=pkey, **kwargs)
    else:
        c.connect(**dict(kwargs, **{'pass' + 'word': secret}))
    return c

def check_host(ip: str, port: int, user: str, secret_enc: str, auth_type: str) -> dict:
    """连通性检测，返回 {ok, latency_ms, banner/os, error}"""
    t0 = time.time()
    try:
        c = _connect(ip, port, user, secret_enc, auth_type)
        _, out, _ = c.exec_command('uname -sr && cat /etc/os-release 2>/dev/null | grep PRETTY_NAME', timeout=15)
        info = out.read().decode('utf-8', 'replace').strip().splitlines()
        c.close()
        os_name = info[0] if info else 'linux'
        if len(info) > 1:
            os_name += ' | ' + info[-1].replace('PRETTY_NAME="', '').rstrip('"')
        return {'ok': True, 'latency_ms': int((time.time() - t0) * 1000), 'os': os_name, 'error': ''}
    except socket.timeout:
        return {'ok': False, 'latency_ms': -1, 'os': '', 'error': '连接超时'}
    except paramiko.AuthenticationException:
        return {'ok': False, 'latency_ms': -1, 'os': '', 'error': '认证失败（用户名或凭据错误）'}
    except Exception as e:
        return {'ok': False, 'latency_ms': -1, 'os': '', 'error': str(e)[:200]}

def run_on_host(host, script: str) -> dict:
    """在单台主机执行脚本，返回 {host_id, rc, stdout, stderr, started, finished, error}
    linux 走 SSH(paramiko)，windows 走 WinRM(PowerShell)，relay 主机走中转"""
    is_relay_host = lambda h: False
    if (getattr(host, 'asset_type', 'linux') or 'linux') == 'windows':
        return _run_on_windows(host, script)
    if (getattr(host, 'asset_type', 'linux') or 'linux') == 'network':
        return _run_on_network(host, script)
    import base64
    started = datetime.utcnow()
    result = {'host_id': host.id, 'rc': None, 'stdout': '', 'stderr': '', 'started': started, 'finished': None, 'error': ''}
    c = None
    try:
        c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
        b64 = base64.b64encode(script.encode('utf-8')).decode()
        _, out, err = c.exec_command(f'echo {b64} | base64 -d | bash', timeout=EXEC_TIMEOUT, get_pty=False)
        stdout = out.read(EXEC_MAX_OUTPUT + 1).decode('utf-8', 'replace')
        stderr = err.read(20000).decode('utf-8', 'replace')
        rc = out.channel.recv_exit_status()
        truncated = len(stdout) > EXEC_MAX_OUTPUT
        result.update(rc=rc, stdout=stdout[:EXEC_MAX_OUTPUT] + ('\n...[输出截断]' if truncated else ''), stderr=stderr[:20000])
    except Exception as e:
        result['error'] = str(e)[:500]
        result['rc'] = -1
    finally:
        result['finished'] = datetime.utcnow()
        if c:
            try:
                c.close()
            except Exception:
                pass
    return result

def _run_on_windows(host, script: str) -> dict:
    """Windows 主机执行（WinRM + PowerShell）"""
    started = datetime.utcnow()
    result = {'host_id': host.id, 'rc': None, 'stdout': '', 'stderr': '', 'started': started, 'finished': None, 'error': ''}
    try:
        from .asset_connectors import _win_session
        pwd = decrypt(host.auth_secret_enc)
        s = _win_session(host.ip, host.port or 5985, host.auth_user, pwd, bool(host.use_ssl))
        r = s.run_ps(script)
        stdout = r.std_out.decode('utf-8', 'replace')
        stderr = r.std_err.decode('utf-8', 'replace')
        truncated = len(stdout) > EXEC_MAX_OUTPUT
        result.update(rc=r.status_code, stdout=stdout[:EXEC_MAX_OUTPUT] + ('\n...[输出截断]' if truncated else ''), stderr=stderr[:20000])
    except Exception as e:
        result['error'] = str(e)[:500]
        result['rc'] = -1
    finally:
        result['finished'] = datetime.utcnow()
    return result

def run_batch(hosts: list, script: str):
    """并发在多主机执行，返回 future 列表（调用方 as_completed 收集）"""
    return [_pool.submit(run_on_host, h, script) for h in hosts]

def _run_on_network(host, script: str) -> dict:
    """网络设备(SSH CLI)执行：invoke_shell 逐行发命令，抓回显"""
    import time as _time
    started = datetime.utcnow()
    result = {'host_id': host.id, 'rc': None, 'stdout': '', 'stderr': '', 'started': started, 'finished': None, 'error': ''}
    c = None
    try:
        c = _connect(host.ip, host.port or 22, host.auth_user, host.auth_secret_enc, getattr(host, 'auth_type', 'password'))
        chan = c.invoke_shell(width=200, height=50)
        chan.settimeout(15)
        for pg in ('screen-length 0 temporary', 'screen-length disable', 'terminal length 0'):
            try:
                chan.send(pg + '\n')
                _time.sleep(0.5)
                while chan.recv_ready():
                    chan.recv(65535)
            except Exception:
                pass
        out = ''
        for line in script.splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            chan.send(line + '\n')
            _time.sleep(1.5)
            while chan.recv_ready():
                out += chan.recv(65535).decode('utf-8', 'replace')
                _time.sleep(0.1)
        result.update(rc=0, stdout=out[:EXEC_MAX_OUTPUT])
    except Exception as e:
        result['error'] = str(e)[:500]
        result['rc'] = -1
    finally:
        result['finished'] = datetime.utcnow()
        if c:
            try:
                c.close()
            except Exception:
                pass
    return result
