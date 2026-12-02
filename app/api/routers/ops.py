"""Operational endpoints: statistics and the audit trail."""
from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import admin_only, get_services, staff_only
from app.api.schemas import AuditEventOut
from app.container import Services

router = APIRouter(tags=["ops"])


@router.get("/stats", dependencies=[Depends(staff_only)], summary="Assessment counters since start-up")
async def stats(svc: Services = Depends(get_services)) -> Dict[str, int]:
    return svc.triage.stats


@router.get("/audit", response_model=List[AuditEventOut], dependencies=[Depends(admin_only)],
            summary="Append-only audit trail (admin)")
async def audit(limit: int = Query(200, ge=1, le=1000), entity_id: Optional[str] = None,
                svc: Services = Depends(get_services)) -> List[AuditEventOut]:
    return [AuditEventOut.from_domain(e) for e in await svc.audit.list(limit, entity_id)]
