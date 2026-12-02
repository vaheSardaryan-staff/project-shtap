# ADR-0005: Stateless JWT bearer tokens; identity only from the token

**Context.** v1 had no authentication. Anyone could acknowledge a CRITICAL alert on behalf of any doctor by sending `{"staff_id": "D-01"}`.

**Decision.** Staff sign in with a username and password (scrypt hash) and receive a short-lived HS256 JWT (one shift, 8 h) with `sub`, `role`, `staff_id` and `iss`. Server-side role checks: nurse / physician / admin. **The acknowledging clinician is always the token's `staff_id`**; the request body cannot name anyone. Patients use the public endpoints, which are rate-limited. The SPA keeps the token in `sessionStorage`.

**Alternatives rejected.**
* *Server sessions with a cookie*: simple, but they need CSRF protection and a session store.
* *OAuth2/OIDC with a hospital IdP*: the right production answer (see consequences), but out of scope without an IdP.
* *localStorage*: the token would survive closing the browser on shared ward computers.

**Consequences.** + Stateless and testable; impersonation is impossible by construction. − Tokens cannot be revoked before expiry. The production path is OIDC, plus a deny-list or short tokens with refresh. − An XSS could read `sessionStorage`; mitigated by a strict CSP and React's escaping.
