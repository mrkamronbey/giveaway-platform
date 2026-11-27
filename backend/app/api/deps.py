from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.permissions import has_permission
from app.core.tokens import TokenError, decode_access_token
from app.models import AdminUser, Contest

DbSession = Annotated[AsyncSession, Depends(get_session)]
_bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else None)


async def get_current_admin(
    request: Request,
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AdminUser:
    token = credentials.credentials if credentials else None
    # EventSource cannot send headers: allow ?token= only for SSE streams.
    if token is None and request.url.path.endswith("/stream"):
        token = request.query_params.get("token")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Avtorizatsiya talab qilinadi", headers={"WWW-Authenticate": "Bearer"})
    settings = get_settings()
    try:
        payload = decode_access_token(token, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token yaroqsiz yoki muddati o'tgan") from exc
    admin = await session.get(AdminUser, payload["admin_id"])
    if admin is None or not admin.is_active or payload.get("ver", 0) != admin.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Hisob faol emas")
    request.state.admin = admin
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(get_current_admin)]


def require(permission: str):
    async def _dep(admin: CurrentAdmin) -> AdminUser:
        if not has_permission(admin.role.permissions, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Ushbu amal uchun ruxsat yo'q")
        return admin

    return Depends(_dep)


def can(admin: AdminUser, permission: str) -> bool:
    return has_permission(admin.role.permissions, permission)


async def get_contest_or_404(session: AsyncSession, contest_id: int) -> Contest:
    contest = await session.get(Contest, contest_id)
    if contest is None or contest.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Konkurs topilmadi")
    return contest


def paginate_params(page: int = 1, page_size: int = 25) -> tuple[int, int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    return page, page_size
