"""Our own JWTs: HS256, signed with hmac. Claims: sub (uid), iat, exp."""

import base64
import hashlib
import hmac
import json
import time

_HEADER = {"alg": "HS256", "typ": "JWT"}


class InvalidToken(Exception):
    pass


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(signing_input: str, secret: str) -> str:
    return _b64e(hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest())


def issue(uid: str, secret: str, ttl_s: int, now: float | None = None) -> str:
    now = int(time.time() if now is None else now)
    claims = {"sub": uid, "iat": now, "exp": now + ttl_s}
    signing_input = (_b64e(json.dumps(_HEADER, separators=(",", ":")).encode()) + "."
                     + _b64e(json.dumps(claims, separators=(",", ":")).encode()))
    return f"{signing_input}.{_sign(signing_input, secret)}"


def verify(token: str, secret: str, now: float | None = None) -> dict:
    """Returns the claims, or raises InvalidToken."""
    try:
        header_b64, claims_b64, signature = token.split(".")
        header = json.loads(_b64d(header_b64))
        claims = json.loads(_b64d(claims_b64))
    except (ValueError, TypeError):
        raise InvalidToken("malformed token") from None
    if header.get("alg") != "HS256":  # never accept "none" or other algorithms
        raise InvalidToken("unsupported algorithm")
    if not hmac.compare_digest(signature, _sign(f"{header_b64}.{claims_b64}", secret)):
        raise InvalidToken("bad signature")
    if not isinstance(claims.get("exp"), int) or claims["exp"] <= (time.time() if now is None else now):
        raise InvalidToken("token expired")
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise InvalidToken("bad claims")
    return claims
