"""Connect Telegram: each clinician links (and unlinks) their own Telegram chat for alert pages."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import Principal, get_services, staff_only
from app.api.schemas import TelegramLinkOut, TelegramStatusOut
from app.container import Services
from app.orchestration.telegram import TelegramError, TelegramLinks

router = APIRouter(tags=["telegram"], dependencies=[Depends(staff_only)])


def _service(svc: Services) -> TelegramLinks:
    if svc.telegram is None:
        raise HTTPException(404, "Telegram paging is not configured on this server")
    return svc.telegram


def _clinician(user: Principal) -> str:
    if user.staff_id is None:
        raise HTTPException(403, "only rostered clinicians receive alert pages")
    return user.staff_id


@router.get("/telegram", response_model=TelegramStatusOut, summary="Whether your Telegram is connected")
async def telegram_status(user: Principal = Depends(staff_only),
                          svc: Services = Depends(get_services)) -> TelegramStatusOut:
    if svc.telegram is None:
        return TelegramStatusOut(enabled=False)
    if user.staff_id is None:
        return TelegramStatusOut(enabled=True, can_link=False)
    link = await svc.telegram.link_for(user.staff_id)
    return TelegramStatusOut(enabled=True, can_link=True, linked=link is not None,
                             display=link.display if link else None, linked_at=link.linked_at if link else None)


@router.post("/telegram/link", response_model=TelegramLinkOut,
             summary="A one-time Telegram link (10 minutes) that connects your chat when you press Start")
async def create_telegram_link(user: Principal = Depends(staff_only),
                               svc: Services = Depends(get_services)) -> TelegramLinkOut:
    service = _service(svc)
    try:
        url, expires = await service.create_link(_clinician(user), actor=user.username)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except TelegramError as exc:
        raise HTTPException(502, str(exc)) from exc
    return TelegramLinkOut(url=url, expires_at=expires)


@router.delete("/telegram/link", status_code=204, summary="Disconnect your Telegram (no more pages there)")
async def delete_telegram_link(user: Principal = Depends(staff_only),
                               svc: Services = Depends(get_services)) -> Response:
    service = _service(svc)
    if not await service.unlink(_clinician(user), actor=user.username):
        raise HTTPException(404, "your Telegram is not connected")
    return Response(status_code=204)
