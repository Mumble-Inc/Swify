# Decisions

Recorded architectural and product choices for Swify.

## Teaching over automation

**Decision:** Swify is initially a **teaching system**, not an automation system.

**Rationale:** Users learn durable skills; Swify highlights and waits rather than clicking on their behalf. Reduces trust, safety, and ToS concerns while matching the product vision.

**Status:** Accepted (initial MVP)

---

## Desktop first

**Decision:** **Desktop** is the first platform.

**Rationale:** Screen observation and system-wide overlay require desktop OS integration. Mobile and web are out of scope until the core loop is proven on desktop.

**Status:** Accepted (initial MVP)

---

## Local AI first

**Decision:** **Local AI** is preferred initially to keep the prototype at **zero cost**.

**Rationale:** Avoids API spend and data egress during PoC; tradeoffs include model size and hardware requirements. Cloud or hybrid models can be revisited after the overlay and verification loop work.

**Status:** Accepted (initial MVP)

---

## Separate reasoning and rendering

**Decision:** **AI reasoning** and **visual rendering** must remain **separate**.

**Rationale:** Enables parallel development, clearer testing, and swapping models or overlay engines without cross-contamination. Aligns with modular repo layout (`shared/` contracts, isolated `apps/desktop` overlay vs backend AI).

**Status:** Accepted (initial MVP)

---

## Orchestrator separate from product

**Decision:** The **`orchestrator/`** package is **development tooling** for building Swify, not part of the shipped application.

**Rationale:** Keeps LangGraph-based automation, repo mutation, and agent loops out of desktop/backend runtime paths. Reduces coupling and avoids shipping build-time AI to end users.

**Status:** Accepted (initial MVP)
