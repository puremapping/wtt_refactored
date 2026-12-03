#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""密码哈希共享逻辑（纯 hashlib，无 DB / config 依赖）。

父项目（app.services.auth）与子项目（wtt_miniapp）共用同一套密码算法，
避免两处各写一份导致迭代轮数/编码方式漂移。

⚠️ 只放纯哈希。token 签名依赖 SECRET_KEY、用户 CRUD 依赖 DB，仍在 app.services.auth。
"""
import hashlib
import hmac
import os

PBKDF2_ROUNDS = 200_000


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":")
        salt = bytes.fromhex(salt_hex)
    except (ValueError, AttributeError):
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return hmac.compare_digest(dk.hex(), dk_hex)
