"""资产管理路由：Linux/Windows 服务器、数据库、网络设备 统一纳管"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import Host, AuditLog
from ..crypto import encrypt
from ..executor import check_host
from ..asset_connectors import check_asset, DB_TYPES, DB_DEFAULT_PORTS
from ..deps import require_feature
router = APIRouter(prefix='/api/hosts', tags=['hosts'], dependencies=[Depends(get_current_user)])
ASSET_TYPES = ('linux', 'windows', 'database', 'network')
DEFAULT_PORT = {'linux': 22, 'windows': 5985, 'database': 3306, 'network': 161}

class HostIn(BaseModel):
    name: str
    ip: str
    port: int = 0
    asset_type: str = 'linux'
    auth_type: str = 'password'
    auth_user: str = 'root'
    auth_secret: str
    group_name: str = '默认分组'
    tags: str = ''
    db_type: str = ''
    db_name: str = ''
    use_ssl: bool = False
    vendor: str = ''
    location: str = ''
    remark: str = ''
    rdp_port: int = 3389
    win_mode: str = 'rdp'
    net_mode: str = 'snmp'

class HostUpdate(BaseModel):
    name: Optional[str] = None
    ip: Optional[str] = None
    port: Optional[int] = None
    asset_type: Optional[str] = None
    auth_user: Optional[str] = None
    auth_secret: Optional[str] = None
    group_name: Optional[str] = None
    tags: Optional[str] = None
    db_type: Optional[str] = None
    db_name: Optional[str] = None
    use_ssl: Optional[bool] = None
    vendor: Optional[str] = None
    location: Optional[str] = None
    remark: Optional[str] = None
    rdp_port: Optional[int] = None
    win_mode: Optional[str] = None
    net_mode: Optional[str] = None

def _brief(h: Host) -> dict:
    return {'id': h.id, 'name': h.name, 'ip': h.ip, 'port': h.port, 'asset_type': h.asset_type or 'linux', 'os_name': h.os_name, 'group_name': h.group_name, 'tags': h.tags, 'auth_type': h.auth_type, 'auth_user': h.auth_user, 'status': h.status, 'db_type': h.db_type or '', 'db_name': h.db_name or '', 'use_ssl': bool(h.use_ssl), 'vendor': h.vendor or '', 'location': h.location or '', 'remark': h.remark or '', 'rdp_port': h.rdp_port or 3389, 'win_mode': h.win_mode or 'rdp', 'net_mode': h.net_mode or 'snmp', 'hw_info': h.hw_info or '', 'last_check': h.last_check.isoformat() if h.last_check else None, 'created_at': h.created_at.isoformat() if h.created_at else None}

def _validate(body, is_update=False):
    at = getattr(body, 'asset_type', None) or 'linux'
    if at not in ASSET_TYPES:
        raise HTTPException(400, f"asset_type 必须是 {'/'.join(ASSET_TYPES)}")
    if at == 'database':
        dbt = getattr(body, 'db_type', '') or ''
        if dbt and dbt.lower() not in DB_TYPES:
            raise HTTPException(400, f"db_type 必须是 {'/'.join(DB_TYPES)}")
        if not is_update and (not dbt):
            raise HTTPException(400, '数据库资产必须选择 db_type')
    if at == 'windows':
        wm = getattr(body, 'win_mode', 'rdp') or 'rdp'
        if wm not in ('rdp', 'winrm'):
            raise HTTPException(400, 'win_mode 必须是 rdp/winrm')
    if at == 'network':
        nm = getattr(body, 'net_mode', 'snmp') or 'snmp'
        if nm not in ('snmp', 'ssh'):
            raise HTTPException(400, 'net_mode 必须是 snmp/ssh')
    if not is_update:
        secret_required = not (at == 'windows' and (getattr(body, 'win_mode', 'rdp') or 'rdp') == 'rdp')
        if secret_required and (not (body.auth_secret or '').strip()):
            raise HTTPException(400, '凭据不能为空（SNMP 填 community 如 public；SSH 填密码）')

def _effective_port(obj, at: str) -> int:
    p = getattr(obj, 'port', 0) or 0
    if p:
        return p
    if at == 'database':
        return DB_DEFAULT_PORTS.get((getattr(obj, 'db_type', '') or '').lower(), 3306)
    if at == 'windows':
        return 5985 if (getattr(obj, 'win_mode', 'rdp') or 'rdp') == 'winrm' else 3389
    if at == 'network':
        return 22 if (getattr(obj, 'net_mode', 'snmp') or 'snmp') == 'ssh' else 161
    return DEFAULT_PORT.get(at, 22)

@router.get('')
def list_hosts(group: str='', asset_type: str='', user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import visible_host_ids
    q = db.query(Host)
    ids = visible_host_ids(db, user)
    if ids is not None:
        q = q.filter(Host.id.in_(ids or [0]))
    if group:
        q = q.filter(Host.group_name == group)
    if asset_type:
        q = q.filter(Host.asset_type == asset_type)
    return [_brief(h) for h in q.order_by(Host.id).all()]

@router.get('/groups')
def list_groups(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import visible_host_ids
    q = db.query(Host.group_name)
    ids = visible_host_ids(db, user)
    if ids is not None:
        q = q.filter(Host.id.in_(ids or [0]))
    rows = q.distinct().all()
    return sorted({r[0] for r in rows})
CSV_COLUMNS = [('name', '名称*'), ('ip', 'IP/主机*'), ('asset_type', '类型(linux|windows|database|network)'), ('port', '端口(空=按类型默认)'), ('auth_user', '用户名'), ('auth_secret', '密码/密钥/community(导出不含!)'), ('group_name', '分组'), ('tags', '标签(逗号分隔)'), ('location', '位置'), ('remark', '备注'), ('db_type', '数据库类型(mysql|postgresql|oracle|sqlserver|redis)'), ('db_name', '数据库名'), ('use_ssl', 'SSL(true|false)'), ('vendor', '网络设备厂商'), ('win_mode', 'Windows模式(rdp|winrm)'), ('net_mode', '网络模式(snmp|ssh)'), ('rdp_port', 'RDP端口')]

@router.post('', dependencies=[Depends(require_perm('asset_manage'))])
def create_host(body: HostIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from sqlalchemy import text as _lock_sql
    db.execute(_lock_sql('UPDATE orgs SET id=id WHERE id=1'))
    _validate(body)
    from .orgs import user_org_id
    from ..org_models import Organization
    org_id = user_org_id(user)
    org = db.get(Organization, org_id)
    if org and org.max_hosts:
        n = db.query(Host).filter(Host.org_id == org_id).count()
        if n >= org.max_hosts:
            raise HTTPException(403, f'租户「{org.name}」最多纳管 {org.max_hosts} 台资产（当前 {n}）')
    if not org or not org.enabled:
        raise HTTPException(403, '所属租户已停用，无法新增资产')
    from ..enterprise import get_constraints
    cons = get_constraints()
    limit = cons.get('max_hosts')
    if limit is not None and db.query(Host).count() >= limit:
        raise HTTPException(403, f"当前版本（{cons.get('edition', 'community')}）最多纳管 {limit} 台资产，请按需要升级版本或增加授权额度")
    port = _effective_port(body, body.asset_type)
    dup = db.query(Host).filter(Host.ip == body.ip, Host.port == port, Host.asset_type == body.asset_type, Host.org_id == org_id).first()
    if dup:
        raise HTTPException(409, f'该资产已存在（#{dup.id} {dup.name}）')
    h = Host(name=body.name, ip=body.ip, port=port, asset_type=body.asset_type, auth_type=body.auth_type, auth_user=body.auth_user, auth_secret_enc=encrypt(body.auth_secret or ''), group_name=body.group_name, tags=body.tags, db_type=(body.db_type or '').lower(), db_name=body.db_name, use_ssl=body.use_ssl, vendor=body.vendor, location=body.location, remark=body.remark, rdp_port=body.rdp_port or 3389, win_mode=body.win_mode or 'rdp', net_mode=body.net_mode or 'snmp', org_id=org_id)
    db.add(h)
    db.add(AuditLog(action='host.create', actor_type='human', user_id=getattr(user, 'username', ''), target=f'{body.asset_type}:{body.name}({body.ip})', detail=f'org={org_id}'))
    db.commit()
    db.refresh(h)
    return _brief(h)

@router.put('/{host_id}', dependencies=[Depends(require_perm('asset_manage'))])
def update_host(host_id: int, body: HostUpdate, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import get_host_scoped
    h = get_host_scoped(db, user, host_id)
    _validate(body, is_update=True)
    for field in ('name', 'ip', 'port', 'asset_type', 'auth_user', 'group_name', 'tags', 'db_name', 'vendor', 'location', 'remark', 'rdp_port', 'win_mode', 'net_mode'):
        v = getattr(body, field)
        if v is not None:
            setattr(h, field, v)
    if body.db_type is not None:
        h.db_type = body.db_type.lower()
    if body.use_ssl is not None:
        h.use_ssl = body.use_ssl
    if body.auth_secret:
        h.auth_secret_enc = encrypt(body.auth_secret)
        h.hw_info = ''
    if not h.port:
        h.port = _effective_port(h, h.asset_type or 'linux')
    db.add(AuditLog(action='host.update', actor_type='human', target=h.name))
    db.commit()
    return _brief(h)

@router.delete('/{host_id}', dependencies=[Depends(require_perm('asset_manage'))])
def delete_host(host_id: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import get_host_scoped
    h = get_host_scoped(db, user, host_id)
    db.add(AuditLog(action='host.delete', actor_type='human', user_id=getattr(user, 'username', ''), target=f'{h.asset_type}:{h.name}({h.ip})'))
    db.delete(h)
    db.commit()
    return {'ok': True}

def _apply_check_result(h: Host, r: dict):
    h.status = 'online' if r.get('ok') else 'offline'
    if r.get('ok'):
        info = r.get('os') or r.get('detail') or ''
        if info:
            h.os_name = str(info)[:120]
        if (h.asset_type or 'linux') == 'linux' and (not h.hw_info):
            try:
                from ..collector import collect_hw_info
                hw = collect_hw_info(h)
                if hw:
                    h.hw_info = hw
            except Exception:
                pass
    h.last_check = datetime.utcnow()

@router.post('/{host_id}/check')
def check(host_id: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """连通性检测（按资产类型自动分流：SSH/WinRM/数据库/SNMP）"""
    from .orgs import get_host_scoped
    h = get_host_scoped(db, user, host_id)
    r = check_asset(h)
    _apply_check_result(h, r)
    db.commit()
    return r

@router.post('/check-all')
def check_all(asset_type: str='', user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import visible_host_ids
    q = db.query(Host)
    ids = visible_host_ids(db, user)
    if ids is not None:
        q = q.filter(Host.id.in_(ids or [0]))
    if asset_type:
        q = q.filter(Host.asset_type == asset_type)
    out = []
    for h in q.all():
        r = check_asset(h)
        _apply_check_result(h, r)
        out.append({'id': h.id, 'name': h.name, 'asset_type': h.asset_type or 'linux', **r})
    db.commit()
    return out

@router.get('/{host_id}/rdp')
def download_rdp(host_id: int, db: Session=Depends(get_db), user=Depends(get_current_user)):
    """生成 .rdp 文件下载，双击唤起本机 mstsc 远程桌面。
    出于安全，密码不写入文件（mstsc 连接时手动输入）——.rdp 的 password 字段
    是 Windows DPAPI 加密、绑定本机用户，无法由服务端代生成。"""
    from .orgs import get_host_scoped
    h = get_host_scoped(db, user, host_id)
    if (h.asset_type or 'linux') != 'windows':
        raise HTTPException(400, '仅 Windows 服务器资产支持 RDP 连接')
    rdp_port = h.rdp_port or 3389
    content = f'full address:s:{h.ip}:{rdp_port}\r\nusername:s:{h.auth_user}\r\nscreen mode id:i:2\r\ndesktopwidth:i:1920\r\ndesktopheight:i:1080\r\nsession bpp:i:32\r\nwinposstr:s:0,1,0,0,1920,1080\r\ncompression:i:1\r\nkeyboardhook:i:2\r\naudiocapturemode:i:0\r\nvideoplaybackmode:i:1\r\ndisplayconnectionbar:i:1\r\nenableworkspacereconnect:i:0\r\ndisable full window drag:i:1\r\ndisable menu anims:i:1\r\ndisable themes:i:0\r\ndisable cursor setting:i:0\r\nbitmapcachepersistenable:i:1\r\nauthentication level:i:0\r\nnegotiate security layer:i:1\r\nredirectclipboard:i:1\r\nredirectdrives:i:0\r\nredirectprinters:i:0\r\nautoreconnection enabled:i:1\r\nprompt for credentials:i:1\r\n'
    who = getattr(user, 'username', '') or ''
    db.add(AuditLog(action='host.rdp', actor_type='human', user_id=who, target=f'{h.name}({h.ip}:{rdp_port})', detail='下载RDP连接文件'))
    db.commit()
    fname = f'{h.name}.rdp'
    body = b'\xff\xfe' + content.encode('utf-16-le')
    from urllib.parse import quote
    return Response(content=body, media_type='application/x-rdp', headers={'Content-Disposition': f"""attachment; filename="host-{host_id}.rdp"; filename*=UTF-8''{quote(fname)}"""})
