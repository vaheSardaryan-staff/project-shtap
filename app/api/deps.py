"""FastAPI dependencies: service access, authentication, authorisation, rate limiting."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.container import Services
from app.core.security import decode_access_token
from app.domain.staff import UserRole

_bearer = HTTPBearer(auto_error=False, description="JWT from POST /api/v1/auth/login")


def get_services(request: Request) -> Services:
    return request.app.state.services


@dataclass(frozen=True)
class Principal:
    username: str
    role: UserRole
    staff_id: Optional[str]
    name: str


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
                 svc: Services = Depends(get_services)) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = decode_access_token(creds.credentials, svc.settings)
        return Principal(claims["sub"], UserRole(claims["role"]), claims.get("staff_id"),
                         claims.get("name", claims["sub"]))
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"}) from None


def require_roles(*roles: UserRole) -> Callable[[Principal], Principal]:
    def check(user: Principal = Depends(current_user)) -> Principal:
        if roles and user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient role")
        return user
    return check


staff_only = require_roles(UserRole.NURSE, UserRole.PHYSICIAN, UserRole.ADMIN)
admin_only = require_roles(UserRole.ADMIN)


def public_rate_limit(request: Request, svc: Services = Depends(get_services)) -> None:
    client = request.client.host if request.client else "unknown"
    retry_after = svc.rate_limiter.hit(f"{client}:{request.url.path}")
    if retry_after is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many requests",
                            headers={"Retry-After": str(max(1, int(retry_after)))})
