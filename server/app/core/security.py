import hashlib
import hmac
import secrets
import time
from collections import OrderedDict
from threading import Lock

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException

from .config import settings

secret = settings.jwt_secret.get_secret_value().encode()
hasher = PasswordHasher(type=Type.ID)
dummy = hasher.hash(secrets.token_hex(32))


def now():
    return int(time.time())


def digest(purpose, value):
    return hmac.digest(secret, f"{purpose}:{value}".encode(), hashlib.sha256).hex()


def verify(value, password):
    try:
        return hasher.verify(value or dummy, password)
    except (VerificationError, InvalidHashError):
        return False


def token(user):
    t = now()
    return jwt.encode(
        {
            "sub": user.id,
            "role": user.role,
            "tv": user.token_version,
            "iat": t,
            "exp": t + 86400 * settings.jwt_expire_days,
        },
        secret,
        algorithm="HS256",
    )


def error(code, status=400, retry=None):
    raise HTTPException(
        status, code, headers={"Retry-After": str(retry)} if retry else None
    )


def decode(header):
    scheme, _, raw = header.partition(" ")
    if scheme.lower() != "bearer":
        error("unauthorized", 401)
    try:
        return jwt.decode(
            raw,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub", "iat", "exp", "tv", "role"]},
        )
    except jwt.InvalidTokenError:
        error("unauthorized", 401)


class Buckets:
    def __init__(self):
        self.lock = Lock()
        self.entries = OrderedDict()

    def allow(self, key, limit, seconds=60):
        with self.lock:
            t = time.monotonic()
            count, last = self.entries.pop(key, (limit, t))
            count = min(limit, count + (t - last) * limit / seconds)
            allowed = count >= 1
            self.entries[key] = (count - int(allowed), t)
            if len(self.entries) > 20000:
                self.entries.popitem(last=False)
            return allowed


buckets = Buckets()
