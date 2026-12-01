"""Shared route dependencies."""

from dataclasses import dataclass

from fastapi import Header

from backend import config
from backend.errors import ApiError
from backend.users import tokens


@dataclass
class CurrentUser:
    uid: str


async def current_user(authorization: str = Header(default="")) -> CurrentUser:
    """The caller, from 'Authorization: Bearer <token>'. Any problem with the token is a 401."""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "unauthorized", "missing bearer token")
    try:
        claims = tokens.verify(token.strip(), config.JWT_SECRET)
    except tokens.InvalidToken as e:
        raise ApiError(401, "unauthorized", str(e)) from None
    return CurrentUser(uid=claims["sub"])
