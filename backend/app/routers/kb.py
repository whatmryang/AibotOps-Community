"""知识库路由：经验卡 CRUD + 全文检索 + AI 待审卡片管理"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..kb_models import KnowledgeItem
from ..models import AuditLog
from .. import kb_engine
router = APIRouter(prefix='/api/kb', tags=['kb'], dependencies=[Depends(get_current_user)])
CATEGORIES = ('incident', 'howto', 'env', 'general')

class KbIn(BaseModel):
    title: str
    category: str = 'general'
    tags: str = ''
    content: str
    reviewed: bool = True

def _brief(k: KnowledgeItem):
    return {'id': k.id, 'title': k.title, 'category': k.category, 'tags': k.tags, 'created_by': k.created_by, 'reviewed': k.reviewed, 'usage_count': k.usage_count or 0, 'last_used_at': k.last_used_at.isoformat() if k.last_used_at else None, 'created_at': k.created_at.isoformat() if k.created_at else None, 'updated_at': k.updated_at.isoformat() if k.updated_at else None, 'content_len': len(k.content or '')}

@router.get('/items')
def list_items(category: str='', q: str='', limit: int=100, page: int=0, reviewed: bool | None=None, popular: bool=False, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    query = db.query(KnowledgeItem)
    if not is_platform_admin(user):
        query = query.filter(KnowledgeItem.org_id == user_org_id(user))
    if category:
        query = query.filter(KnowledgeItem.category == category)
    if q:
        like = f'%{q.strip()[:200]}%'
        query = query.filter(KnowledgeItem.title.ilike(like) | KnowledgeItem.tags.ilike(like) | KnowledgeItem.content.ilike(like))
    if reviewed is not None:
        query = query.filter(KnowledgeItem.reviewed == reviewed)
    ordered = query.order_by(KnowledgeItem.usage_count.desc(), KnowledgeItem.id.desc()) if popular else query.order_by(KnowledgeItem.id.desc())
    size = max(1, min(limit, 500))
    if page > 0:
        total = query.count()
        pending = query.filter(KnowledgeItem.reviewed.is_(False)).count()
        page = min(page, max(1, (total + size - 1) // size))
        rows = ordered.offset((page - 1) * size).limit(size).all()
        return dict(items=[_brief(k) for k in rows], total=total, page=page, pending=pending)
    rows = ordered.limit(size).all()
    return [_brief(k) for k in rows]

@router.get('/search')
def search_items(q: str, limit: int=5, category: str='', user=Depends(get_current_user), db: Session=Depends(get_db)):
    if not q.strip():
        raise HTTPException(400, '查询词为空')
    from .orgs import is_platform_admin, user_org_id
    org_ids = None if is_platform_admin(user) else {user_org_id(user)}
    return kb_engine.search(q.strip(), limit=min(limit, 20), category=category, org_ids=org_ids)

def _kb_scoped(db: Session, user, kid: int) -> KnowledgeItem:
    from .orgs import is_platform_admin, user_org_id
    k = db.get(KnowledgeItem, kid)
    if not k:
        raise HTTPException(404, '卡片不存在')
    if not is_platform_admin(user) and (k.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '卡片不存在')
    return k

@router.get('/items/{kid}')
def get_item(kid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    k = _kb_scoped(db, user, kid)
    d = _brief(k)
    d['content'] = k.content
    return d

@router.post('/items', dependencies=[Depends(require_perm('kb_write'))])
def create_item(body: KbIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    if not body.title.strip() or not body.content.strip():
        raise HTTPException(400, '标题和内容必填')
    if body.category not in CATEGORIES:
        raise HTTPException(400, f"分类必须是 {'/'.join(CATEGORIES)}")
    who = getattr(user, 'username', '') or getattr(user, 'email', '')
    k = KnowledgeItem(title=body.title.strip()[:255], category=body.category, tags=body.tags.strip()[:255], content=body.content, created_by='human', reviewed=body.reviewed, org_id=getattr(user, 'org_id', None) or 1)
    db.add(k)
    db.add(AuditLog(org_id=user.org_id or 1, action='kb.create', actor_type='human', user_id=str(who), target=f'kb:{body.title[:60]}', detail=f'category={body.category}'))
    db.commit()
    db.refresh(k)
    kb_engine.invalidate()
    return _brief(k)

@router.put('/items/{kid}', dependencies=[Depends(require_perm('kb_write'))])
def update_item(kid: int, body: KbIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    k = _kb_scoped(db, user, kid)
    if body.category not in CATEGORIES:
        raise HTTPException(400, f"分类必须是 {'/'.join(CATEGORIES)}")
    who = getattr(user, 'username', '') or getattr(user, 'email', '')
    if not body.title.strip() or not body.content.strip():
        raise HTTPException(400, '标题和内容必填')
    if not k.reviewed:
        body.reviewed = False
    k.title, k.category = (body.title.strip()[:255], body.category)
    k.tags, k.content, k.reviewed = (body.tags.strip()[:255], body.content, body.reviewed)
    db.add(AuditLog(org_id=k.org_id, action='kb.update', actor_type='human', user_id=str(who), target=f'kb#{kid}', detail=body.title[:60]))
    db.commit()
    kb_engine.invalidate()
    return _brief(k)

@router.put('/items/{kid}/review', dependencies=[Depends(require_perm('kb_write'))])
def review_item(kid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """审核通过 AI 创建的经验卡"""
    k = _kb_scoped(db, user, kid)
    k.reviewed = True
    db.add(AuditLog(org_id=k.org_id, user_id=user.username, action='kb.review', actor_type='human', target=f'kb#{kid}', detail=k.title[:60]))
    db.commit()
    kb_engine.invalidate()
    return _brief(k)

@router.delete('/items/{kid}', dependencies=[Depends(require_perm('kb_write'))])
def delete_item(kid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    k = _kb_scoped(db, user, kid)
    who = getattr(user, 'username', '') or getattr(user, 'email', '')
    db.add(AuditLog(org_id=k.org_id, action='kb.delete', actor_type='human', user_id=str(who), target=f'kb#{kid}', detail=k.title[:60]))
    db.delete(k)
    db.commit()
    kb_engine.invalidate()
    return {'ok': True}
SEED_ITEMS = [('howto', 'Linux 磁盘空间排查流程', '磁盘,df,du,排查', '1) df -h 看整体分区使用率，定位爆满挂载点\n2) du -xh --max-depth=2 /path | sort -rh | head -20 逐层下钻找大目录\n3) 常见元凶：/var/log（日志未轮转）、/tmp、docker 镜像容器（docker system df）、journal（journalctl --disk-usage）\n4) 已删除但被进程占用的文件：lsof | grep deleted，重启对应进程释放\n5) 清理原则：先压缩/转移日志，再删缓存，最后考虑业务数据；删除前 ls -lh 确认'), ('howto', 'Linux 内存占用排查流程', '内存,free,OOM,排查', "1) free -h 看 available（不是 free！cache 可回收）\n2) ps aux --sort=-%mem | head -10 找内存大户\n3) 疑似内存泄漏：cat /proc/<pid>/status | grep VmRSS 连续观察增长\n4) OOM 历史：dmesg -T | grep -i 'killed process'\n5) slab 占用高：slabtop 看内核对象；echo 2 > /proc/sys/vm/drop_caches 可临时释放（生产慎用）"), ('incident', 'SSH 被暴力破解的应急处置', 'SSH,爆破,fail2ban,应急', '1) last / lastb 确认爆破来源 IP 与成功登录记录\n2) 若有成功登录：立即改密码、检查 ~/.ssh/authorized_keys 是否被加公钥、crontab -l 和 /etc/cron.d 是否被植入\n3) 防火墙封禁：iptables -I INPUT -s <攻击IP> -j DROP\n4) 长效防护：安装 fail2ban（sshd jail），或改 sshd_config：PermitRootLogin prohibit-password + 只允许密钥登录\n5) 修改 SSH 默认端口可挡 90% 的无差别扫描'), ('howto', '服务假死排查通用流程', '假死,卡死,排查,进程', '1) top 看 CPU（100% 单核=死循环；0%=阻塞等待）与 load\n2) 进程状态：ps -o pid,stat,wchan,cmd -p <pid>，D 状态=不可中断 IO 等待\n3) Python 服务：py-spy dump --pid <pid> 看栈；Java 用 jstack\n4) 端口通但不响应：curl -v --max-time 5 区分 TCP 层与应用层\n5) 检查依赖：数据库连接池耗尽、磁盘满、DNS 超时是三大常见根因\n6) 保留现场后再重启：先 dump 栈/日志，restart 会销毁证据')]

@router.post('/seed', dependencies=[Depends(require_perm('kb_write'))])
def seed_items(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import user_org_id
    org = user_org_id(user)
    existing = {k.title for k in db.query(KnowledgeItem).filter(KnowledgeItem.org_id == org).all()}
    added = 0
    for cat, title, tags, content in SEED_ITEMS:
        if title in existing:
            continue
        db.add(KnowledgeItem(title=title, category=cat, tags=tags, content=content, created_by='human', reviewed=True, org_id=org))
        added += 1
    db.commit()
    kb_engine.invalidate()
    return {'added': added, 'total': db.query(KnowledgeItem).filter(KnowledgeItem.org_id == org).count()}
