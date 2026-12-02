"""Authentication for staff."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Principal, current_user, get_services, public_rate_limit
from app.api.schemas import LoginRequest, TokenResponse, UserOut
from app.container import Services
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(public_rate_limit)])
async def login(body: LoginRequest, svc: Services = Depends(get_services)) -> TokenResponse:
    user = await svc.accounts.authenticate(body.username, body.password)
    if user is None:
        raise HTTPException(401, "invalid username or password")
    return TokenResponse(
        access_token=create_access_token(user, svc.settings),
        expires_in=svc.settings.jwt_ttl_minutes * 60,
        user=UserOut(username=user.username, display_name=user.display_name,
                     role=user.role.value, staff_id=user.staff_id),
    )


@router.get("/me", response_model=UserOut)
async def me(user: Principal = Depends(current_user)) -> UserOut:
    return UserOut(username=user.username, display_name=user.name, role=user.role.value,
                   staff_id=user.staff_id)
