"""API models for the users area."""

from datetime import datetime

from pydantic import BaseModel, Field

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,32}$"


class RegisterRequest(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN, description="3-32 letters, digits, '_', '.', '-'. Case-insensitive.")
    password: str = Field(min_length=8, max_length=200)
    registration_key: str = Field(description="Shared secret from the admin (REGISTRATION_KEY).")


class LoginRequest(BaseModel):
    username: str = Field(max_length=32)
    password: str = Field(max_length=200)


class UserOut(BaseModel):
    uid: str
    username: str
    created_at: datetime


class TokenResponse(BaseModel):
    token: str
    expires_in: int = Field(description="Seconds until the token expires.")
    user: UserOut
