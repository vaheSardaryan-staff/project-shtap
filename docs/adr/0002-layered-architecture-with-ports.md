# ADR-0002: Layered architecture with repository ports

**Context.** In v1 the triage engine returned the HTTP response model, and the booking and alert services imported the API schemas. Storage was a set of dicts inside the services. Adding a database or a second interface (CLI, message queue) would have meant changing the core.

**Decision.** Four layers with an inward dependency rule:
`api → orchestration → domain ← persistence`, with `engine/nlp/knowledge` used by orchestration.
* `domain/`: dataclasses (`Assessment`, `Booking`, `Alert`, `StaffMember`) and `Protocol` repository interfaces. No framework imports.
* `api/schemas.py`: the only Pydantic DTOs, mapped with `from_attributes` / `from_domain`.
* `container.py`: the single composition root that picks concrete classes.

**Alternatives rejected.** *Pydantic models as domain objects* (fewer classes, but they couple the core to HTTP validation semantics). *Full hexagonal/DDD with use-case classes per endpoint* (too much ceremony for this size).

**Consequences.** + The engine and services are tested without HTTP. + Swapping storage is one class per aggregate. + The CLI and the evaluation script reuse the engine directly. − Some mapping code (DTO ↔ domain), kept small by `from_attributes`.
