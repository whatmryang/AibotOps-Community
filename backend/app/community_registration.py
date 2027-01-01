"""Free registration. Only explicit enroll / withdraw commands contact the issuer."""
import base64
import hashlib
import os
import re
import secrets
from threading import Lock
from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
PUBLIC_KEY = bytes.fromhex('66f0c060ba5df08a69ddf9b8ed372908c1826a920977ddcab09797b9bf974779')
lock = Lock()
URL = 'https://www.jyops.cn/admin/api/community/license'
NOTICE = '2027-01-01'

class Consent(BaseModel):
    model_config = ConfigDict(extra='forbid')
    accepted: StrictBool
    notice: str

def submit(action, claim):
    try:
        r = httpx.post(URL, json={'action': action, 'claim': claim, 'notice': NOTICE}, trust_env=False, follow_redirects=False, timeout=12)
        if r.status_code == 429:
            raise HTTPException(429, '请求过于频繁，请稍后再试')
        if r.status_code == 409:
            raise HTTPException(409, '登记说明已更新，请先升级社区版再领取')
        if r.status_code == 200 and isinstance((res := r.json()), dict) and (res.get('ok') is True):
            return res
    except (ValueError, httpx.HTTPError):
        pass
    raise HTTPException(502, '官网暂未返回有效回执，可稍后重试。现有功能不受影响。')

def verify(code, claim):
    if not re.fullmatch('JYCE1-[A-Za-z0-9_-]{86}', code):
        return False
    try:
        signature = base64.urlsafe_b64decode(code[6:] + '==')
        if base64.urlsafe_b64encode(signature).decode().rstrip('=') != code[6:]:
            return False
        Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(signature, b'jyops:ce:v1:' + claim.encode('ascii'))
        return True
    except (InvalidSignature, ValueError):
        return False

def save(path, text):
    tmp = path.with_name('.' + secrets.token_hex(12))
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 384), 'w') as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def register(app, auth, data, log):
    seed = data / 'community-registration.seed'
    receipt = data / 'community-registration.code'

    def identifier():
        if not seed.exists():
            return None
        raw = seed.read_text('ascii')
        if not re.fullmatch('[a-f0-9]{32}', raw):
            raise HTTPException(409, '本地登记文件异常，请核对原数据卷')
        return 'JYREQ1-' + hashlib.sha256(raw.encode()).hexdigest()[:32]

    def state():
        claim = identifier()
        confirmed = bool(claim and receipt.is_file() and verify(receipt.read_text('ascii'), claim))
        return dict(started=bool(claim), confirmed=confirmed, notice=NOTICE)

    @app.get('/api/community')
    def status(key=Depends(auth)):
        with lock:
            return state()

    @app.post('/api/community/{action}')
    def change(action: str, body: Consent, key=Depends(auth)):
        if not body.accepted or body.notice != NOTICE or action not in ('enroll', 'withdraw'):
            raise HTTPException(422, '请先核对登记说明并确认操作')
        if not lock.acquire(blocking=False):
            raise HTTPException(409, '正在处理上次请求，请稍后再试')
        try:
            if action == 'enroll':
                if state()['confirmed']:
                    return state()
                if not seed.exists():
                    save(seed, secrets.token_hex(16))
                claim = identifier()
                response = submit('enroll', claim)
                code = response.get('code')
                if not isinstance(code, str) or not verify(code, claim):
                    raise HTTPException(502, '官网签名校验未通过，未保存授权码')
                save(receipt, code)
                log('社区授权', '已领取 · 离线验签通过')
            elif seed.exists():
                if submit('withdraw', identifier()).get('withdrawn') is not True:
                    raise HTTPException(502, '撤回尚未确认，请稍后再试')
                receipt.unlink(missing_ok=True)
                seed.unlink(missing_ok=True)
                log('社区授权', '登记已撤回')
            return state()
        finally:
            lock.release()
