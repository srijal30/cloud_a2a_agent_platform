"""users area: register, login, tokens."""

import asyncio
import hmac

from backend import config
from backend.errors import ApiError, not_found
from backend.users import passwords, tokens
from backend.users.schemas import TokenResponse, UserOut
from db import users
from db.models import UserDoc


def _user_out(uid: str, user: UserDoc) -> UserOut:
    return UserOut(uid=uid, username=user.username, created_at=user.created_at)


def _token_response(uid: str, user: UserDoc) -> TokenResponse:
    token = tokens.issue(uid, config.JWT_SECRET, config.TOKEN_TTL_S)
    return TokenResponse(token=token, expires_in=config.TOKEN_TTL_S, user=_user_out(uid, user))


async def register(username: str, password: str, registration_key: str) -> TokenResponse:
    if not config.REGISTRATION_KEY:
        raise ApiError(403, "registration_closed", "registration is closed")
    if not hmac.compare_digest(registration_key.encode(), config.REGISTRATION_KEY.encode()):
        raise ApiError(403, "bad_registration_key", "invalid registration key")
    user = UserDoc(username=username.lower(), password_hash=await asyncio.to_thread(passwords.hash_password, password))
    uid = await asyncio.to_thread(users.create_user, user)
    if uid is None:
        raise ApiError(409, "username_taken", "that username is taken")
    return _token_response(uid, user)


async def login(username: str, password: str) -> TokenResponse:
    found = await asyncio.to_thread(users.get_user_by_username, username.lower())
    stored = found[1].password_hash if found else passwords.DUMMY_HASH
    ok = await asyncio.to_thread(passwords.verify_password, password, stored)
    if not found or not ok:
        raise ApiError(401, "bad_credentials", "invalid username or password")
    return _token_response(*found)


async def get_me(uid: str) -> UserOut:
    user = await asyncio.to_thread(users.get_user, uid)
    if user is None:
        raise not_found("user not found")
    return _user_out(uid, user)
