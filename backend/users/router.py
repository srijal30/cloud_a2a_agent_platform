"""users area routes."""

from fastapi import APIRouter, Depends

from backend.deps import CurrentUser, current_user
from backend.users import service
from backend.users.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api")


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
async def register(body: RegisterRequest) -> TokenResponse:
    return await service.register(body.username, body.password, body.registration_key)


@router.post("/auth/login", response_model=TokenResponse)
async def login(body: LoginRequest) -> TokenResponse:
    return await service.login(body.username, body.password)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser = Depends(current_user)) -> UserOut:
    return await service.get_me(user.uid)
