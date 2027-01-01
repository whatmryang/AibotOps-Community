"""文件管理引擎：paramiko SFTP（Linux/SSH 模式网络设备）

安全边界（与 Web 终端同级的第三人工通道）：
- 写操作（上传/编辑/删除/分发）仅限人工经 API 发起，每次写审计；
- AI 只有只读工具 file_list/file_read（ai_tools.py），不存在 AI 写文件通道。
Windows(WinRM/RDP)/SNMP 网络设备无 SFTP，直接拒绝。
"""
import stat as _stat
import time
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from .executor import _connect
_pool = ThreadPoolExecutor(max_workers=8)
MAX_READ_BYTES = 512 * 1024
MAX_WRITE_BYTES = 20 * 1024 * 1024

class FileManError(Exception):
    pass

def _sftp(host):
    if (host.asset_type or 'linux') == 'windows':
        raise FileManError('Windows 资产不支持文件管理（WinRM/RDP 无 SFTP 通道）')
    if (host.asset_type or 'linux') == 'database':
        raise FileManError('数据库资产不支持文件管理')
    if (host.asset_type or 'linux') == 'network' and (host.net_mode or 'snmp') != 'ssh':
        raise FileManError('SNMP 模式网络设备不支持文件管理（SSH 模式可用）')
    c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
    try:
        return (c, c.open_sftp())
    except Exception:
        c.close()
        raise

def list_dir(host, path: str) -> list:
    """列目录：返回 [{name, path, is_dir, size, mtime, mode}]，目录在前按名排序"""
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        path = path or '/'
        entries = []
        for a in sftp.listdir_attr(path):
            p = path.rstrip('/') + '/' + a.filename
            entries.append({'name': a.filename, 'path': p, 'is_dir': bool(a.st_mode & _stat.S_IFDIR), 'size': a.st_size, 'mtime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(a.st_mtime)) if a.st_mtime else '', 'mode': _stat.filemode(a.st_mode)})
        entries.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))
        return entries
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def stat_path(host, path: str) -> dict:
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        a = sftp.stat(path)
        return {'size': a.st_size, 'is_dir': bool(a.st_mode & _stat.S_IFDIR), 'mode': _stat.filemode(a.st_mode)}
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def read_text(host, path: str) -> dict:
    """文本预览：{content, size, truncated, binary}"""
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        a = sftp.stat(path)
        if a.st_size > MAX_READ_BYTES * 4:
            raise FileManError(f'文件过大（{a.st_size // 1048576}MB），请下载查看')
        with sftp.open(path, 'rb') as f:
            data = f.read(MAX_READ_BYTES + 1)
        truncated = len(data) > MAX_READ_BYTES
        data = data[:MAX_READ_BYTES]
        try:
            text = data.decode('utf-8')
            binary = b'\x00' in data
        except UnicodeDecodeError:
            text = ''
            binary = True
        return {'content': text, 'size': a.st_size, 'truncated': truncated, 'binary': binary, 'version': hashlib.sha256(data).hexdigest() if not truncated and (not binary) else ''}
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def download(host, path: str) -> bytes:
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        a = sftp.stat(path)
        if a.st_size > MAX_WRITE_BYTES * 5:
            raise FileManError(f'文件过大（{a.st_size // 1048576}MB），超过下载上限 100MB')
        with sftp.open(path, 'rb') as f:
            data = f.read(MAX_WRITE_BYTES * 5 + 1)
            if len(data) > MAX_WRITE_BYTES * 5:
                raise FileManError('文件超过下载上限')
            return data
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def _check_version(data, expected):
    if expected and hashlib.sha256(data).hexdigest() != expected:
        raise FileManError('文件已被其他操作修改，请保留草稿并重新读取')

def write_text(host, path: str, content: str, backup: bool=True, *, expected='', exclusive=False):
    data = content.encode('utf-8')
    if len(data) > MAX_WRITE_BYTES:
        raise FileManError('写入超过 20 MB 上限')
    if not path or path.endswith('/') or path.split('/')[-1] in ('.', '..'):
        raise FileManError('请指定有效文件名')
    c, sftp = _sftp(host)
    try:
        bak = ''
        if not exclusive and (backup or expected):
            try:
                with sftp.open(path, 'rb') as f:
                    old = f.read(MAX_WRITE_BYTES + 1)
            except FileNotFoundError:
                if expected:
                    raise FileManError('原文件已移除，请重新读取')
                exclusive = True
            else:
                if len(old) > MAX_WRITE_BYTES:
                    raise FileManError('文件过大，未执行覆盖')
                _check_version(old, expected)
                if backup:
                    bak = path + '.aibotbak'
                    try:
                        previous = sftp.lstat(bak)
                    except FileNotFoundError:
                        previous = None
                    if previous is not None:
                        import uuid
                        bak += '.' + uuid.uuid4().hex[:12]
                    try:
                        with sftp.open(bak, 'wx') as bf:
                            bf.chmod(384)
                            bf.write(old)
                        with sftp.open(bak, 'rb') as bf:
                            if bf.read(len(old) + 1) != old:
                                raise FileManError('备份校验不一致')
                    except Exception as exc:
                        raise FileManError('备份写入或校验失败，原文件未覆盖') from exc
                    if expected:
                        with sftp.open(path, 'rb') as f:
                            _check_version(f.read(MAX_WRITE_BYTES + 1), expected)
        try:
            with sftp.open(path, 'wx' if exclusive else 'wb') as f:
                f.write(data)
        except FileExistsError as exc:
            raise FileManError('同名文件已存在，未覆盖') from exc
        except Exception as exc:
            if bak:
                raise FileManError('保存未完成，请核对原文件，备份位于 ' + bak) from exc
            raise
        return dict(ok=True, size=len(data), backup=bak, version=hashlib.sha256(data).hexdigest())
    finally:
        try:
            sftp.close()
        finally:
            c.close()

def sftp_readall(sftp, path) -> bytes:
    with sftp.open(path, 'rb') as f:
        return f.read()

def upload(host, path: str, data: bytes, exclusive: bool=False) -> dict:
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        if len(data) > MAX_WRITE_BYTES:
            raise FileManError('文件超过 20MB 上传上限')
        with sftp.open(path, 'wx' if exclusive else 'wb') as f:
            f.write(data)
        return {'ok': True, 'size': len(data)}
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def mkdir(host, path: str) -> dict:
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        sftp.mkdir(path)
        return {'ok': True}
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def remove(host, path: str) -> dict:
    """删文件或空目录"""
    c = sftp = None
    try:
        c, sftp = _sftp(host)
        a = sftp.stat(path)
        if a.st_mode & _stat.S_IFDIR:
            sftp.rmdir(path)
        else:
            sftp.remove(path)
        return {'ok': True}
    finally:
        if sftp:
            try:
                sftp.close()
            except Exception:
                pass
        if c:
            try:
                c.close()
            except Exception:
                pass

def distribute(hosts: list, path: str, data: bytes) -> list:
    if len(data) > MAX_WRITE_BYTES:
        raise FileManError('文件超过 20MB 分发上限')
    from concurrent.futures import wait
    results = []
    jobs = {}

    def item(h, **values):
        results.append(dict(host_id=h.id, host=h.name, ok=False, **values) if 'ok' not in values else dict(host_id=h.id, host=h.name, **values))
    for h in hosts:
        try:
            jobs[_pool.submit(upload, h, path, data)] = h
        except Exception:
            item(h, error='未能排队，请稍后重试')
    done, pending = wait(jobs, timeout=120)
    for f in done:
        try:
            res = f.result()
        except Exception as exc:
            item(jobs[f], error=str(exc)[:160])
        else:
            item(jobs[f], ok=True, size=res['size'])
    for f in pending:
        cancelled = f.cancel()
        item(jobs[f], uncertain=not cancelled, error='超时未开始' if cancelled else '等待超时，结果未知，请先核对目标文件')
    return sorted(results, key=lambda r: (r['host'], r['host_id']))
