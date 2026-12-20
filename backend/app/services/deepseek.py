"""个人密钥仅发往 DeepSeek 官方接口。"""
import base64
import hashlib
import json
import re

import httpx
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

ENDPOINT = "https://api.deepseek.com"
MODEL = "deepseek-flash"


def key_store(user_id: int) -> Fernet:
    # 独立用途及账号绑定。后端和 worker 使用同一部署密钥。
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                   info=f"learncard/deepseek/v1/{user_id}".encode()).derive(settings.jwt_secret.encode())
    return Fernet(base64.urlsafe_b64encode(derived))


def key_version(encrypted: str | None) -> str | None:
    return hashlib.sha256(encrypted.encode()).hexdigest() if encrypted else None


class KeyCheckError(ValueError):
    pass


def verify_key(key: str) -> None:
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{12,200}", key):
        raise KeyCheckError("请粘贴以 sk- 开头的完整 DeepSeek API Key")
    try:
        response = httpx.get(ENDPOINT + "/models", headers={"Authorization": "Bearer " + key},
                             timeout=10, follow_redirects=False)
        if response.status_code in (401, 403):
            raise KeyCheckError("密钥无效或没有访问权限，请重新复制")
        if response.status_code == 429:
            raise KeyCheckError("验证过于频繁，请稍后再试")
        response.raise_for_status()
        models = response.json()["data"]
        if not any(item["id"] == MODEL for item in models):
            raise KeyCheckError("当前密钥无法使用 DeepSeek Flash")
    except (httpx.HTTPError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
        raise KeyCheckError("暂时无法验证 DeepSeek，请稍后重试") from None
