"""HTTP API (versioned under /api/v1)."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.orchestration.notifications import Alert
from app.orchestration.staff import StaffMember
from app.schemas import (
    AcknowledgeRequest, AlertEventOut, AlertOut, BatchTriageRequest, BookingRequest,
    BookingResponse, DutyUpdate, StaffOut, TriageRequest, TriageResponse,
)

router = APIRouter()


def services(request: Request):
    return request.app.state.services


# --------------------------------------------------------------------------- triage
@router.post("/triage", response_model=TriageResponse, tags=["triage"],
             summary="Classify a free-text symptom description (hy / ru / en)")
async def triage(body: TriageRequest, svc=Depends(services)) -> TriageResponse:
    return svc.triage.assess(body)


@router.post("/triage/batch", response_model=List[TriageResponse], tags=["triage"],
             summary="Classify up to 100 descriptions (evaluation / QA)")
async def triage_batch(body: BatchTriageRequest, svc=Depends(services)) -> List[TriageResponse]:
    return [svc.triage.assess(item) for item in body.items]


# --------------------------------------------------------------------------- booking
@router.post("/bookings", response_model=BookingResponse, status_code=201, tags=["booking"],
             summary="Request an appointment — triaged, routed and possibly intercepted")
async def create_booking(body: BookingRequest, svc=Depends(services)) -> BookingResponse:
    return svc.bookings.request(body).to_response()


@router.get("/bookings/{booking_id}", response_model=BookingResponse, tags=["booking"])
async def get_booking(booking_id: str, svc=Depends(services)) -> BookingResponse:
    booking = svc.bookings.get(booking_id)
    if booking is None:
        raise HTTPException(404, "booking not found")
    return booking.to_response()


# --------------------------------------------------------------------------- alerts
def _alert_out(a: Alert) -> AlertOut:
    return AlertOut(
        alert_id=a.alert_id, priority=a.priority.name, status=a.status, title=a.title,
        summary=a.summary, triage_level=a.triage_level, flags=a.flags, booking_id=a.booking_id,
        patient_id=a.patient_id, assessment_id=a.assessment_id, assigned_to=a.assigned_to,
        escalation_step=a.escalation_step, created_at=a.created_at, ack_deadline=a.ack_deadline,
        acknowledged_by=a.acknowledged_by,
        history=[AlertEventOut(at=e.at, event=e.event, detail=e.detail) for e in a.history],
    )


@router.get("/alerts", response_model=List[AlertOut], tags=["staff alerts"],
            summary="Staff alert feed, most urgent first")
async def list_alerts(status: Optional[str] = Query(None, description="Filter by status"),
                      svc=Depends(services)) -> List[AlertOut]:
    return [_alert_out(a) for a in svc.alerts.list(status)]


@router.get("/alerts/{alert_id}", response_model=AlertOut, tags=["staff alerts"])
async def get_alert(alert_id: str, svc=Depends(services)) -> AlertOut:
    alert = svc.alerts.get(alert_id)
    if alert is None:
        raise HTTPException(404, "alert not found")
    return _alert_out(alert)


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut, tags=["staff alerts"])
async def acknowledge_alert(alert_id: str, body: AcknowledgeRequest, svc=Depends(services)) -> AlertOut:
    if svc.alerts.get(alert_id) is None:
        raise HTTPException(404, "alert not found")
    try:
        return _alert_out(svc.alerts.acknowledge(alert_id, body.staff_id, body.note))
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


# --------------------------------------------------------------------------- staff
def _staff_out(m: StaffMember) -> StaffOut:
    return StaffOut(staff_id=m.staff_id, name=m.name, role=m.role, languages=m.languages,
                    on_duty=m.on_duty, escalation_rank=m.escalation_rank)


@router.get("/staff", response_model=List[StaffOut], tags=["staff alerts"])
async def list_staff(on_duty: Optional[bool] = None, svc=Depends(services)) -> List[StaffOut]:
    members = svc.roster.on_duty() if on_duty else svc.roster.all()
    return [_staff_out(m) for m in members]


@router.patch("/staff/{staff_id}", response_model=StaffOut, tags=["staff alerts"])
async def update_duty(staff_id: str, body: DutyUpdate, svc=Depends(services)) -> StaffOut:
    if svc.roster.get(staff_id) is None:
        raise HTTPException(404, "staff member not found")
    return _staff_out(svc.roster.set_on_duty(staff_id, body.on_duty))


# --------------------------------------------------------------------------- knowledge
@router.get("/ontology/concepts", tags=["knowledge base"],
            summary="SNOMED CT concepts known to the classifier")
async def list_concepts(lang: str = "en", svc=Depends(services)):
    weights = svc.kb.rules.concept_weights
    return [
        {"sctid": c.sctid, "key": c.key, "fsn": c.fsn, "semantic_tag": c.semantic_tag,
         "body_system": c.body_system, "term": c.term(lang), "terms": c.terms,
         "acuity_weight": weights[c.key]}
        for c in svc.kb.ontology.concepts
    ]


@router.get("/ontology/concepts/{ref}", tags=["knowledge base"])
async def get_concept(ref: str, svc=Depends(services)):
    concept = svc.kb.ontology.find(ref)
    if concept is None:
        raise HTTPException(404, "concept not found")
    matchers = [m.description for m in svc.kb.lexicon.matchers if m.concept_key == concept.key]
    rules = [r.id for r in svc.kb.rules.rules if concept.key in r.when.referenced_concepts()]
    return {"sctid": concept.sctid, "key": concept.key, "fsn": concept.fsn,
            "body_system": concept.body_system, "terms": concept.terms,
            "acuity_weight": svc.kb.rules.concept_weights[concept.key],
            "lexicon_matchers": matchers, "referenced_by_rules": rules}


@router.get("/rules", tags=["knowledge base"], summary="Inference rule tables (transparency)")
async def list_rules(svc=Depends(services)):
    rb = svc.kb.rules
    return {
        "version": rb.version,
        "levels": [vars(lv) for lv in rb.levels],
        "modifier_adjustments": rb.modifier_adjustments,
        "rules": [{"id": r.id, "title": r.title, "category": r.category,
                   "add": r.then.add, "floor": r.then.floor, "flags": list(r.then.flags),
                   "concepts": r.when.referenced_concepts(), "rationale": r.rationale}
                  for r in rb.rules],
    }


@router.get("/stats", tags=["ops"], summary="Assessment counters since start-up")
async def stats(svc=Depends(services)):
    return dict(svc.triage.stats)
