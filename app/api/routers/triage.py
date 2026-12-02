"""Triage endpoints."""
from __future__ import annotations

import asyncio
from typing import List

from fastapi import APIRouter, Depends

from app.api.deps import get_services, public_rate_limit, staff_only
from app.api.schemas import BatchTriageRequest, TriageRequest, TriageResponse
from app.container import Services

router = APIRouter(tags=["triage"])


@router.post("/triage", response_model=TriageResponse, dependencies=[Depends(public_rate_limit)],
             summary="Classify a free-text symptom description (hy / ru / en)")
async def triage(body: TriageRequest, svc: Services = Depends(get_services)) -> TriageResponse:
    assessment = await asyncio.to_thread(svc.triage.assess, body.to_domain())
    return TriageResponse.model_validate(assessment)


@router.post("/triage/batch", response_model=List[TriageResponse], dependencies=[Depends(staff_only)],
             summary="Classify up to 100 descriptions (staff: evaluation / QA)")
async def triage_batch(body: BatchTriageRequest,
                       svc: Services = Depends(get_services)) -> List[TriageResponse]:
    def run() -> list:
        return [svc.triage.assess(item.to_domain()) for item in body.items]
    return [TriageResponse.model_validate(a) for a in await asyncio.to_thread(run)]
