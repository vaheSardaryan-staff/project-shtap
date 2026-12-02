"""On-duty roster."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Principal, get_services, staff_only
from app.api.schemas import DutyUpdate, StaffOut
from app.container import Services
from app.domain.staff import AuditEvent, UserRole
from app.orchestration.events import DomainEvent

router = APIRouter(tags=["staff"], dependencies=[Depends(staff_only)])


@router.get("/staff", response_model=List[StaffOut])
async def list_staff(on_duty: Optional[bool] = None, svc: Services = Depends(get_services)) -> List[StaffOut]:
    members = await svc.staff.all()
    if on_duty is not None:
        members = [m for m in members if m.on_duty == on_duty]
    return [StaffOut.from_domain(m) for m in members]


@router.patch("/staff/{staff_id}", response_model=StaffOut,
              summary="Go on / off duty (yourself, or anyone as admin)")
async def update_duty(staff_id: str, body: DutyUpdate, user: Principal = Depends(staff_only),
                      svc: Services = Depends(get_services)) -> StaffOut:
    if user.role is not UserRole.ADMIN and user.staff_id != staff_id:
        raise HTTPException(403, "you can only change your own duty status")
    member = await svc.staff.set_on_duty(staff_id, body.on_duty)
    if member is None:
        raise HTTPException(404, "staff member not found")
    await svc.audit.record(AuditEvent(user.username, "staff.duty_changed", "staff", staff_id,
                                      f"on_duty={body.on_duty}"))
    svc.bus.publish(DomainEvent("staff", member))
    if body.on_duty:
        await svc.alerts.retry_unassigned()
    return StaffOut.from_domain(member)
