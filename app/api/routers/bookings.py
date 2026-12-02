"""Booking endpoints: the patient-facing entry point of the orchestration loop."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_services, public_rate_limit, staff_only
from app.api.schemas import (
    BookingLookupRequest,
    BookingProgressOut,
    BookingRequest,
    BookingResponse,
    BookingSummaryOut,
)
from app.container import Services

router = APIRouter(tags=["booking"])


@router.post("/bookings", response_model=BookingResponse, status_code=201,
             dependencies=[Depends(public_rate_limit)],
             summary="Request an appointment: triaged, routed and possibly intercepted")
async def create_booking(body: BookingRequest, svc: Services = Depends(get_services)) -> BookingResponse:
    return BookingResponse.from_domain(await svc.bookings.request(body.to_domain()))


# POST, not GET: the reference stays out of URLs, browser history and access logs.
@router.post("/bookings/track", response_model=BookingProgressOut, dependencies=[Depends(public_rate_limit)],
             summary="Where a request is now, by its reference: the stage only, no personal or clinical details")
async def track_booking(body: BookingLookupRequest, svc: Services = Depends(get_services)) -> BookingProgressOut:
    progress = await svc.bookings.progress(body.reference)
    if progress is None:
        raise HTTPException(404, "no request with this reference")
    return BookingProgressOut.from_domain(progress)


@router.get("/bookings", response_model=List[BookingSummaryOut], dependencies=[Depends(staff_only)])
async def list_bookings(limit: int = Query(50, ge=1, le=500),
                        svc: Services = Depends(get_services)) -> List[BookingSummaryOut]:
    return [BookingSummaryOut.from_domain(b) for b in await svc.bookings.list_recent(limit)]


@router.get("/bookings/{booking_id}", response_model=BookingResponse, dependencies=[Depends(staff_only)])
async def get_booking(booking_id: str, svc: Services = Depends(get_services)) -> BookingResponse:
    booking = await svc.bookings.get(booking_id)
    if booking is None:
        raise HTTPException(404, "booking not found")
    return BookingResponse.from_domain(booking)
