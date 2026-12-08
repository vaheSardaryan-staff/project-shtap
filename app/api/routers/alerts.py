"""Staff alert feed and acknowledgement."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import Principal, get_services, staff_only
from app.api.schemas import AcknowledgeRequest, AlertOut, AlertPolicyOut
from app.container import Services
from app.domain.alerts import AlertStatus
from app.orchestration.notifications import MAX_REMINDERS

router = APIRouter(tags=["staff alerts"], dependencies=[Depends(staff_only)])


@router.get("/alerts", response_model=List[AlertOut], summary="Alert feed, open and most urgent first")
async def list_alerts(status: Optional[AlertStatus] = Query(None, description="Filter by status"),
                      svc: Services = Depends(get_services)) -> List[AlertOut]:
    return [AlertOut.from_domain(a) for a in await svc.alerts.list(status)]


@router.get("/alerts/policy", response_model=AlertPolicyOut,
            summary="Acknowledgement timeouts per priority and the reminder limit")
async def alert_policy(svc: Services = Depends(get_services)) -> AlertPolicyOut:
    return AlertPolicyOut(ack_timeouts=dict(svc.alerts.ack_timeouts), max_reminders=MAX_REMINDERS)


@router.get("/alerts/{alert_id}", response_model=AlertOut)
async def get_alert(alert_id: str, svc: Services = Depends(get_services)) -> AlertOut:
    alert = await svc.alerts.get(alert_id)
    if alert is None:
        raise HTTPException(404, "alert not found")
    return AlertOut.from_domain(alert)


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut,
             summary="Acknowledge as the signed-in clinician (stops escalation)")
async def acknowledge_alert(alert_id: str, body: AcknowledgeRequest,
                            user: Principal = Depends(staff_only),
                            svc: Services = Depends(get_services)) -> AlertOut:
    if user.staff_id is None:
        raise HTTPException(403, "only rostered clinicians can acknowledge alerts")
    try:
        alert = await svc.alerts.acknowledge(alert_id, user.staff_id, body.note, actor=user.username)
    except KeyError:
        raise HTTPException(404, "alert not found") from None
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    return AlertOut.from_domain(alert)
