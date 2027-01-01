"""知识库检索引擎：中文友好的字符 bigram TF-IDF + 标题/标签加权

纯 Python 无外部依赖（不依赖 embedding API），万级卡片毫秒响应。
索引全量内存构建，卡片变更后失效重建（写少读多场景足够）。
"""
import math
import re
import threading
import time
from collections import Counter
from .db import SessionLocal
from .kb_models import KnowledgeItem
_index = {'built_at': 0, 'docs': [], 'df': Counter(), 'n': 0}
_TTL = 60
_lock = threading.Lock()
_TOKEN_RE = re.compile('[a-z0-9_]+')

def tokenize(text: str):
    """英文按词、中文按字符 bigram，混合输出"""
    text = text.lower()
    toks = _TOKEN_RE.findall(text)
    han_runs = re.findall('[\\u4e00-\\u9fff]+', text)
    for run in han_runs:
        if len(run) == 1:
            toks.append(run)
        else:
            toks.extend((run[i:i + 2] for i in range(len(run) - 1)))
    return toks

def _build():
    now = time.time()
    if now - _index['built_at'] < _TTL:
        return
    with _lock:
        if now - _index['built_at'] < _TTL:
            return
        db = SessionLocal()
        try:
            docs = []
            df = Counter()
            for k in db.query(KnowledgeItem).all():
                title_toks = tokenize(k.title)
                tag_toks = tokenize(k.tags.replace(',', ' ')) if k.tags else []
                body_toks = tokenize(k.content[:20000])
                weighted = title_toks * 3 + tag_toks * 3 + body_toks
                tf = Counter(weighted)
                docs.append({'id': k.id, 'title': k.title, 'category': k.category, 'tags': k.tags, 'created_by': k.created_by, 'reviewed': k.reviewed, 'usage_count': k.usage_count, 'org_id': getattr(k, 'org_id', 1) or 1, 'tf': tf, 'len': max(len(weighted), 1), 'snippet_src': k.content})
                df.update(set(weighted))
            _index['docs'] = docs
            _index['df'] = df
            _index['n'] = len(docs)
            _index['built_at'] = now
        finally:
            db.close()

def invalidate():
    _index['built_at'] = 0

def _snippet(text: str, query: str, width: int=160) -> str:
    """截取包含查询关键词的片段"""
    low = text.lower()
    pos = -1
    for t in set(tokenize(query)):
        if len(t) < 2:
            continue
        p = low.find(t)
        if p >= 0 and (pos < 0 or p < pos):
            pos = p
    if pos < 0:
        return text[:width].replace('\n', ' ')
    start = max(0, pos - width // 3)
    return ('…' if start > 0 else '') + text[start:start + width].replace('\n', ' ') + '…'

def search(query: str, limit: int=5, category: str='', org_ids: set | None=None, reviewed_only=True) -> list:
    """返回 [{id,title,category,tags,score,snippet,created_by,reviewed,usage_count}]
    org_ids: 租户过滤集合（None=不过滤，平台级调用）"""
    _build()
    q_toks = [t for t in set(tokenize(query)) if len(t) >= 1]
    if not q_toks or not _index['n']:
        return []
    n = _index['n']
    results = []
    for d in _index['docs']:
        if category and d['category'] != category:
            continue
        if org_ids is not None and d.get('org_id', 1) not in org_ids:
            continue
        if reviewed_only and (not d['reviewed']):
            continue
        score = 0.0
        hit = 0
        for t in q_toks:
            tf = d['tf'].get(t, 0)
            if tf == 0:
                continue
            hit += 1
            idf = math.log((n + 1) / (_index['df'].get(t, 0) + 1)) + 1
            score += (1 + math.log(tf)) * idf
        if hit == 0:
            continue
        score *= (hit / len(q_toks)) ** 1.5
        score *= 1 + math.log1p(d['usage_count']) * 0.1
        results.append((score, d))
    results.sort(key=lambda x: -x[0])
    out = []
    candidates = results[:max(1, min(50, limit))]
    with SessionLocal() as db:
        query_live = db.query(KnowledgeItem).filter(KnowledgeItem.id.in_([d['id'] for _, d in candidates]))
        if org_ids is not None:
            query_live = query_live.filter(KnowledgeItem.org_id.in_(org_ids))
        if reviewed_only:
            query_live = query_live.filter(KnowledgeItem.reviewed.is_(True))
        current = {k.id: k for k in query_live.all()}
    for score, d in candidates:
        k = current.get(d['id'])
        if not k or (category and k.category != category):
            continue
        d = dict(d, title=k.title, category=k.category, tags=k.tags, snippet_src=k.content, reviewed=k.reviewed, usage_count=k.usage_count)
        out.append({'id': d['id'], 'title': d['title'], 'category': d['category'], 'tags': d['tags'], 'score': round(score, 2), 'snippet': _snippet(d['snippet_src'], query), 'created_by': d['created_by'], 'reviewed': d['reviewed'], 'usage_count': d['usage_count']})
    return out

def get_content(item_id: int, org_id=None) -> dict:
    """取全文（AI 命中后可拉全文），并累计使用计数"""
    from datetime import datetime
    from .kb_models import KbUsageLog
    db = SessionLocal()
    try:
        k = db.get(KnowledgeItem, item_id)
        if not k or not k.reviewed or (org_id is not None and k.org_id != org_id):
            return {}
        k.usage_count = (k.usage_count or 0) + 1
        k.last_used_at = datetime.utcnow()
        db.add(KbUsageLog(item_id=item_id))
        db.commit()
        return {'id': k.id, 'title': k.title, 'category': k.category, 'tags': k.tags, 'content': k.content[:8000], 'created_by': k.created_by, 'reviewed': k.reviewed}
    finally:
        db.close()
