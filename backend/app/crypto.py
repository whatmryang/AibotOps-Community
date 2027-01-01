"""凭据加密：AES-256-GCM，主密钥独立文件（与数据库分离）"""
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .config import KEY_FILE

def _load_key() -> bytes:
    if KEY_FILE.exists():
        return KEY_FILE.read_bytes()
    key = AESGCM.generate_key(bit_length=256)
    KEY_FILE.write_bytes(key)
    try:
        os.chmod(KEY_FILE, 384)
    except OSError:
        pass
    return key

def encrypt(plain: str) -> str:
    """返回 'nonce_hex:cipher_hex'"""
    key = _load_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plain.encode('utf-8'), None)
    return nonce.hex() + ':' + ct.hex()

def decrypt(blob: str) -> str:
    nonce_hex, ct_hex = blob.split(':', 1)
    key = _load_key()
    return AESGCM(key).decrypt(bytes.fromhex(nonce_hex), bytes.fromhex(ct_hex), None).decode('utf-8')
