# Architecture Decision Records

Each record states a decision, the context that forced it, the alternatives that were rejected and the consequences that were accepted.

| # | Decision | Status |
|---|---|---|
| [0001](0001-rule-based-nlp-with-semantic-fallback.md) | Deterministic rule-based NLP with an optional semantic fallback | Accepted |
| [0002](0002-layered-architecture-with-ports.md) | Layered architecture with repository ports (dependency inversion) | Accepted |
| [0003](0003-persistence-and-optimistic-locking.md) | SQLAlchemy async, SQLite in dev / PostgreSQL in prod, optimistic locking | Accepted |
| [0004](0004-live-updates-sse.md) | Server-Sent Events for live staff updates | Accepted |
| [0005](0005-authentication-jwt.md) | Stateless JWT bearer tokens, identity only from the token | Accepted |
| [0006](0006-evaluation-methodology.md) | Frozen held-out corpus, baseline and safety-oriented metrics | Accepted |
