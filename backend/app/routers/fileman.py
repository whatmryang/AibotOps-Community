"""文件管理路由：SFTP 浏览/预览/编辑/上传/下载/删除/批量分发

安全模型：与 Web 终端同级的人工通道——全部接口 get_current_user，写操作（编辑/上传/删除/
分发）require_admin 之外还逐次写审计；AI 无写文件通道（只读工具在 ai_tools.py）。
仅 linux / SSH 模式网络设备可用，其余资产类型 400。
"""
import base64
from typing import NoReturn
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File as FastFile, Form
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import Host, AuditLog
from .. import fileman
router = APIRouter(prefix='/api/files', tags=['files'], dependencies=[Depends(get_current_user)])

def _get_host(host_id: int, db: Session, user=None) -> Host:
    """取主机；带 user 时做租户隔离（跨租户按404）"""
    if user is not None:
        from .orgs import get_host_scoped
        return get_host_scoped(db, user, host_id)
    h = db.get(Host, host_id)
    if not h:
        raise HTTPException(404, '主机不存在')
    return h

def _guard(e: Exception) -> NoReturn:
    """把 fileman/IO 异常翻译为 HTTP 错误；必抛（NoReturn 语义）"""
    if isinstance(e, fileman.FileManError):
        raise HTTPException(400, str(e))
    if isinstance(e, (IOError, OSError)):
        raise HTTPException(404, f'路径不存在或无权限: {str(e)[:120]}')
    raise HTTPException(502, f'操作失败: {str(e)[:200]}')

def _audit(db: Session, user, action: str, h: Host, detail: str):
    db.add(AuditLog(action=action, actor_type='human', user_id=user.username[:64], org_id=h.org_id or 1, target=f'{h.name}({h.ip})', detail=detail[:400]))
    db.commit()

@router.get('/{host_id}/ls')
def ls(host_id: int, path: str='/', user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        entries = fileman.list_dir(h, path)
    except Exception as e:
        _guard(e)
    return {'path': path, 'entries': entries}

@router.get('/{host_id}/read')
def read(host_id: int, path: str, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        return fileman.read_text(h, path)
    except Exception as e:
        _guard(e)

class WriteIn(BaseModel):
    path: str
    content: str
    backup: bool = True
    expected: str = ''
    exclusive: bool = False

@router.put('/{host_id}/write', dependencies=[Depends(require_perm('file_write'))])
def write(host_id: int, body: WriteIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        r = fileman.write_text(h, body.path, body.content, body.backup, expected=body.expected, exclusive=body.exclusive)
    except Exception as e:
        _guard(e)
    _audit(db, user, 'file.write', h, f"{body.path} ({r['size']}B, backup={bool(r['backup'])})")
    return r

@router.get('/{host_id}/download')
def download(host_id: int, path: str, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        data = fileman.download(h, path)
    except Exception as e:
        _guard(e)
    _audit(db, user, 'file.download', h, f'{path} ({len(data)}B)')
    fname = path.rsplit('/', 1)[-1] or 'download'
    return Response(data, media_type='application/octet-stream', headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(fname)}"})

@router.post('/{host_id}/upload', dependencies=[Depends(require_perm('file_write'))])
async def upload(host_id: int, path: str, file: UploadFile=FastFile(...), exclusive: bool=False, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    data = await file.read(fileman.MAX_WRITE_BYTES + 1)
    if len(data) > fileman.MAX_WRITE_BYTES:
        raise HTTPException(413, '文件超过 20 MB')
    if path.endswith('/') and (not file.filename or file.filename in ('.', '..') or any((x in file.filename for x in ('/', '\\', '\x00')))):
        raise HTTPException(400, '文件名无效')
    target = path if not path.endswith('/') else path + (file.filename or 'upload')
    try:
        from starlette.concurrency import run_in_threadpool
        r = await run_in_threadpool(fileman.upload, h, target, data, exclusive=exclusive)
    except FileExistsError:
        raise HTTPException(409, '同名文件已存在，请刷新后确认')
    except Exception as e:
        _guard(e)
    _audit(db, user, 'file.upload', h, f"{target} ({r['size']}B)")
    return r

@router.post('/{host_id}/mkdir', dependencies=[Depends(require_perm('file_write'))])
def mkdir(host_id: int, path: str, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        fileman.mkdir(h, path)
    except Exception as e:
        _guard(e)
    _audit(db, user, 'file.mkdir', h, path)
    return {'ok': True}

@router.delete('/{host_id}/rm', dependencies=[Depends(require_perm('file_write'))])
def remove(host_id: int, path: str, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = _get_host(host_id, db, user)
    try:
        fileman.remove(h, path)
    except Exception as e:
        _guard(e)
    _audit(db, user, 'file.delete', h, path)
    return {'ok': True}

class DistIn(BaseModel):
    host_ids: list[int]
    path: str
    content_b64: str = ''
    source_host_id: int = 0
    source_path: str = ''

@router.post('/distribute', dependencies=[Depends(require_perm('file_write'))])
def distribute(body: DistIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import visible_host_ids
    q = db.query(Host).filter(Host.id.in_(body.host_ids))
    ids = visible_host_ids(db, user)
    if ids is not None:
        q = q.filter(Host.id.in_(ids or [0]))
    hosts = q.all()
    if len(hosts) != len(set(body.host_ids)):
        raise HTTPException(404, '包含不存在或无权访问的主机')
    if not hosts:
        raise HTTPException(400, '无有效目标主机')
    if body.source_host_id and body.source_host_id in body.host_ids:
        raise HTTPException(400, '分发目标不得包含源主机')
    if not body.path.startswith('/') or body.path.endswith('/') or '..' in body.path.split('/') or ('\x00' in body.path):
        raise HTTPException(400, '分发目标必须是绝对路径')
    data = b''
    if body.source_host_id and body.source_path:
        src = _get_host(body.source_host_id, db, user)
        try:
            data = fileman.download(src, body.source_path)
        except Exception as e:
            _guard(e)
        detail = f'from {src.name}:{body.source_path}'
    elif body.content_b64:
        try:
            data = base64.b64decode(body.content_b64)
        except Exception:
            raise HTTPException(400, 'content_b64 不是合法 base64')
        detail = f'inline {len(data)}B'
    else:
        raise HTTPException(400, 'content_b64 或 source_host_id+source_path 必填其一')
    if not data:
        raise HTTPException(400, '内容为空')
    try:
        results = fileman.distribute(hosts, body.path, data)
    except fileman.FileManError as e:
        raise HTTPException(400, str(e))
    ok_n = sum((1 for r in results if r['ok']))
    _audit(db, user, 'file.distribute', hosts[0], f'{body.path} ({detail}) → {len(hosts)}台 成功{ok_n}')
    return {'results': results, 'ok': ok_n, 'total': len(results), 'uncertain': sum((1 for r in results if r.get('uncertain')))}
