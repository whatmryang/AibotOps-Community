"""Explicit, operator-initiated requests for a quote. No inventory reads or background delivery."""
import hashlib
import json
import os
import re
import secrets
import time
from threading import Lock
from typing import Literal
import httpx
from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool

DESTINATION = "https://www.jyops.cn/api/consult"
PAGE = "https://www.jyops.cn/products/aibotops.html#expert"
CATALOG = {
    "incident": ("服务器故障救援", "系统宕机、启动失败、关键服务中断", "按次询价"),
    "system": ("系统维护", "Linux 与 Windows 性能排查、升级和配置", "按次询价"),
    "database": ("数据库运维", "连接故障、慢查询、实例性能优化", "按次询价"),
    "recovery": ("数据与灾难恢复", "误删、磁盘故障、备份恢复评估", "按次询价"),
    "hardening": ("漏洞修复与安全加固", "修复方案、兼容性评估、变更与复检", "按次询价"),
    "security": ("入侵排查与病毒处置", "异常登录、恶意程序、事件分析与取证", "按次询价"),
    "network": ("网络设备运维", "交换机、路由器、防火墙与链路排障", "按次询价"),
    "backup": ("虚拟化与容灾部署", "虚拟化平台、备份策略与恢复演练", "按项目询价"),
    "managed": ("企业运维托管", "周期巡检、值班响应与运维报告", "按月或按年询价"),
}
# Catch obvious accidental pastes. A final manual review is always required.
PRIVATE = re.compile(
    r"-----BEGIN|(?:password|passwd|token|secret|口令|密码|密钥|api[ _-]?key|cookie)\s*[:：=]"
    r"|bearer\s+\S+|(?:https?|ssh|sftp)://|(?:^|[^\d])(?:\d{1,3}\.){3}\d{1,3}(?!\d)"
    r"|[\x00-\x09\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", re.I
)

class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    service: str = Field(min_length=1,max_length=24)
    name: str = Field(default="",max_length=32)
    contact: str = Field(min_length=3,max_length=80)
    detail: str = Field(min_length=5,max_length=600)

class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=32,max_length=64)
    consent: StrictBool
    draft: Draft

def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).digest()

def enabled():
    return os.getenv("CE_EXPERT_ENABLED","1").strip().lower() in ("1","true","yes","on")

def require_enabled():
    if not enabled():
        raise HTTPException(403,"本部署已关闭人工询价")

def payload(draft):
    if draft.service not in CATALOG:
        raise HTTPException(422,"请重新选择服务")
    if any(PRIVATE.search(x) for x in (draft.name,draft.contact,draft.detail)) or "\n" in draft.name+draft.contact:
        raise HTTPException(422,"请移除地址、链接、凭据或控制字符，再检查预览")
    name,_,billing=CATALOG[draft.service]
    return dict(name=draft.name,contact=draft.contact,page=PAGE,
                message=f"【AibotOps 社区版 · {name} · {billing}】\n{draft.detail}")

def post_quote(data):
    # No redirect, cookie jar, inherited client credentials, automatic retries or user-selected URL.
    return httpx.post(DESTINATION, json=data, timeout=httpx.Timeout(18,connect=5),
                      trust_env=False, follow_redirects=False)

def register(app,auth,log):
    drafts={}
    sent_at={}
    lock=Lock()

    def expire(now):
        for cache in (drafts,sent_at):
            for k in list(cache):
                if cache[k][0]<=now:
                    del cache[k]

    @app.get("/api/expert")
    def catalog(key=Depends(auth)):
        return dict(enabled=enabled(),items=[
            dict(id=k,title=v[0],desc=v[1],billing=v[2]) for k,v in CATALOG.items()
        ])

    @app.post("/api/expert/preview")
    def preview(body:Draft,key=Depends(auth)):
        require_enabled()
        data=payload(body)
        ticket=secrets.token_hex(20)
        with lock:
            now=time.monotonic()
            expire(now)
            if len(drafts)>=64 and key not in drafts:
                raise HTTPException(429,"待确认的询价过多，请稍后再试")
            drafts[key]=(now+300,ticket,fingerprint(data))
        return dict(ticket=ticket,preview=data)

    @app.post("/api/expert/confirm")
    def confirm(body:Confirmation,key=Depends(auth)):
        require_enabled()
        if not body.consent:
            raise HTTPException(422,"请先核对内容并同意提交")
        data=payload(body.draft)
        service=body.draft.service
        with lock:
            now=time.monotonic()
            expire(now)
            item=drafts.get(key)
            if not item or item[2]!=fingerprint(data) or not secrets.compare_digest(item[1].encode(),body.ticket.encode()):
                raise HTTPException(409,"预览已过期、已使用或被更新，请重新核对")
            if key in sent_at:
                raise HTTPException(429,"请稍后再提交，先确认上一条询价的结果")
            del drafts[key]
            sent_at[key]=(now+60,)
        state="unknown"
        try:
            r=post_quote(data)
            if r.status_code==429:
                state="limited"
            elif r.status_code in (200,502) and isinstance((resp:=r.json()),dict):
                if r.status_code==200 and resp.get("ok") is True:
                    state="received"
                elif (r.status_code==502 and resp.get("ok") is False
                      and str(resp.get("error","")).startswith("咨询已记下")):
                    state="recorded"
            elif 400<=r.status_code<500:
                state="rejected"
        except (httpx.HTTPError,ValueError):
            pass
        log("专家询价",CATALOG[service][0]+" · "+dict(
            received="已提交",recorded="已入库，通知异常",unknown="结果待核对",
            limited="提交受限",rejected="未受理")[state])
        return dict(state=state)

    return lambda key: discard(drafts,key,lock)

def discard(drafts,key,lock):
    with lock:
        drafts.pop(key,None)
