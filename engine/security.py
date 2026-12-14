import hashlib
import hmac
import os
import time

import jwt

from .config import secret_key

ALGO = "HS256"
TTL = 60 * 60 * 24 * 7


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def make_token(user_id: int) -> str:
    return jwt.encode({"sub": str(user_id), "exp": int(time.time()) + TTL}, secret_key(), algorithm=ALGO)


def read_token(tok: str) -> int | None:
    try:
        return int(jwt.decode(tok, secret_key(), algorithms=[ALGO])["sub"])
    except Exception:
        return None
