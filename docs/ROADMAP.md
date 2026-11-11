# Swify product roadmap

Swify is an **AI visual tutor**: it observes your screen, points at the next control, waits for **you** to act, verifies semantically, and advances. It never operates the computer for you.

This roadmap turns the current macOS proof of concept into a **complete, viable product** while preserving the architecture in [ARCHITECTURE.md](./ARCHITECTURE.md) and the decisions in [DECISIONS.md](./DECISIONS.md).

---

## Vision (12–18 months)

**For:** people who know what they want to do on a computer but not how the UI works (new apps, government portals, creative tools, enterprise SaaS).

**Promise:** “Describe the outcome; Swify walks you through **your** screen, step by step, and only moves on when you actually did it.”

**Not:** RPA, auto-clickers, or “AI does it for you.”

**Success looks like:**

- First useful guidance in **&lt; 15 seconds** after a goal (P95).
- **≥ 80%** of started lessons reach at least step 2 without hard failure (permission / no target).
- Users trust verification (wrong input → recovery, not green checkmarks).

---

## Where the MVP is today

| Area | Mature | Partial | Missing |
|------|--------|---------|---------|
| **Core loop** | Single backend lifecycle, WS + REST, exactly-once advance | — | Lesson resume, pause, history |
| **Desktop shell** | Command bar, overlay, target-app pinning, bundled backend | Overlay progress, stale-server guards | Menu bar app, updates, notarization |
| **Observation** | AX snapshot + focus poll, session-bound target | Time-budgeted AX walk | Multi-display polish, per-app AX profiles |
| **Planning** | `ParsedGoal`, capabilities, state-aware compose | `train_journey`, `web_search`, `open_site` | Rich `general` intent, forms, settings wizards |
| **Grounding** | AX scoring, honest “target not found” | VLM fallback path exists | Production VLM tuning, latency SLO |
| **Verification** | Semantic search/value, mismatch recovery | IRCTC field checks | Broader form/table verification |
| **Flows proven in tests** | Google search adversarial, IRCTC journey (planning) | Live IRCTC AX on real site | Non-browser apps (Mail, Settings, Figma) |
| **GTM** | Local `.app` | — | Install, updates, support, pricing |

**Canonical demo paths today**

1. Safari → “Use Google to find information” → address bar → search → query (with semantic verify).
2. Safari on IRCTC → “Book a train from Chennai to Bangalore on IRCTC” → From/To/search (stops before payment/booking).

---

## Product principles (do not trade away)

1. **Teach, don’t operate** — user performs every click and keystroke.
2. **One state machine** — backend owns progression; client observes and draws.
3. **Accessibility first, vision second** — no fake rectangles.
4. **Semantic verification** — wrong value = mismatch + recovery, not completion.
5. **Goal-driven plans** — no scenario IDs, no hardcoded coordinates for demos.
6. **Honest failure** — permissions, stale bundle, and “can’t see control” are actionable messages.

---

## Roadmap overview

```mermaid
timeline
    title Swify product phases
    section Phase 0 — Trustworthy MVP
        4–6 weeks : Ship-quality macOS build
                  : TCC onboarding
                  : P95 lesson start
    section Phase 1 — Tutor UX
        6–10 weeks : Guidance polish
                   : 3 hero journeys
                   : Recovery & cancel
    section Phase 2 — General tutor
        3–4 months : GENERAL intent quality
                   : More capabilities
                   : Grounding at scale
    section Phase 3 — Product layer
        4–6 months : History & replay
                   : Optional cloud
                   : Voice (optional)
    section Phase 4 — Viable business
        6–12 months : Updates & support
                    : Teams / compliance
                    : Platform expansion
```

---

## Phase 0 — Trustworthy MVP (now → ~6 weeks)

**Goal:** A stranger can install Swify, grant permissions once, complete one hero flow, and believe the product is real—not a hackathon demo.

| Workstream | Deliverables | Done when |
|------------|--------------|-----------|
| **Install & identity** | Notarized or Developer ID signed build; in-app “About / build id”; deterministic bundle | Fresh Mac: install → run without dev servers |
| **Permissions** | First-run TCC wizard; link to Settings; detect CDHash change | User never stuck on silent “Looking at screen…” |
| **Performance** | AX time budget; lesson-start timeouts; HTTP `current_guide` fallback | P95 goal → first instruction &lt; 15s on Safari + Google |
| **Reliability** | Kill stale port 18765; build_id health check | No old-backend Safari rejection |
| **Hero flows frozen** | Google search + IRCTC journey acceptance tests + smoke script | `./scripts/e2e-smoke.sh --all` green in CI |
| **Dogfood metrics** | Local telemetry (opt-in): lesson start, fail reason, step reached | You can answer “where do users drop?” |

**Exit criteria:** 5 external testers complete Google flow without engineer help; IRCTC reaches “search trains” on real Safari with AX granted.

---

## Phase 1 — Tutor experience (6–10 weeks after Phase 0)

**Goal:** Feel like a polished tutor, not a debug overlay.

| Workstream | Deliverables |
|------------|--------------|
| **Guidance UI** | Clear step progress; mismatch copy; “try again” without reopening bar; optional finger/cursor motion (Motion) |
| **Overlay** | Smarter card placement; reduced motion; high-contrast / WCAG AA |
| **Lesson control** | Escape = cancel (exists); **Pause**; **Resume**; explicit “Start over” |
| **Target clarity** | Spotlight + short rationale (“This is the address bar”) |
| **Browser depth** | Chrome/Edge/Arc parity for address bar + search; tab vs window title edge cases |
| **IRCTC / gov-style** | Live grounding on IRCTC AX; date field; safety stop before login/payment (already architectural) |
| **Third hero journey** | e.g. “Export PDF from Preview” or “Join a Zoom meeting”—proves non-browser |

**Exit criteria:** NPS-style “would you use again?” &gt; 40 from 20 testers; median 3+ steps completed per session.

---

## Phase 2 — General-purpose tutor (months 3–4)

**Goal:** Same architecture works for arbitrary apps, not only browser templates.

| Workstream | Deliverables |
|------------|--------------|
| **Understanding** | Robust `understand_goal` + model fallback with strict AX label allowlist |
| **Capabilities** | New primitives: select menu, toggle, scroll-into-view, confirm dialog (observe-only) |
| **Planning** | `compose_plan` for form wizards, multi-page flows, “undo wrong path” |
| **Grounding** | VLM fallback SLO; cache last-good targets per step; re-ground on layout change |
| **Verification** | Table row selected; checkbox state; file saved (title/path signals) |
| **State** | Skip satisfied steps (exists); detect “already on right page” (extend) |
| **Quality** | Adversarial suite per intent; regression for false-positive verify |

**Exit criteria:** 10 distinct goals across browser + 2 native apps with &gt; 70% reaching meaningful progress without engineer intervention.

---

## Phase 3 — Product layer (months 4–6)

**Goal:** Habit and retention—not only one-shot demos.

| Workstream | Deliverables |
|------------|--------------|
| **History** | Local lesson log: goal, steps, outcome, timestamps (privacy-first) |
| **Replay** | “Show me that again” from history (re-plan against live screen) |
| **Suggestions** | Contextual starters from frontmost app (optional, non-creepy) |
| **Voice (optional)** | Push-to-talk goal; TTS for current step—**still user-operated** |
| **Cloud (optional)** | Account for sync history / model routing—not required for core loop |
| **Support** | Export diagnostics bundle (build id, permissions, last fail reason—no secrets) |

**Exit criteria:** 30-day retention &gt; 25% for invited beta; support can diagnose 80% of reports from export bundle.

---

## Phase 4 — Viable business (months 6–12)

**Goal:** Sustainable product and GTM, not a research toy.

| Workstream | Deliverables |
|------------|--------------|
| **Distribution** | Auto-update (Tauri updater); website; pricing page |
| **Monetization** | e.g. free tier (N lessons/month) + Pro (unlimited, priority models)—hypothesis to validate |
| **Teams** | Shared playbooks (“Onboard new hire to Salesforce”); admin policy (no cloud screen storage by default) |
| **Compliance** | Data handling doc; on-device-first processing; optional enterprise MDM notes |
| **Platform** | Windows feasibility spike (AX → UI Automation); **only if** macOS PMF proven |
| **Partnerships** | ISV “Swify-guided mode” embed SDK (long-term; API stable first) |

**Exit criteria:** Paying users or LOIs; CAC/LTV model; &lt; 5% crash rate on lesson start.

---

## Architecture evolution (cross-cutting)

Keep modules separable so two engineers can parallelize:

```
                    ┌─────────────────────────────────────┐
                    │           Product UI (React)         │
                    │  command · overlay · onboarding      │
                    └─────────────────┬───────────────────┘
                                      │ WS + REST
                    ┌─────────────────▼───────────────────┐
                    │     Tutoring service (FastAPI)       │
                    │  lifecycle · plan · ground · verify  │
                    └─────────────────┬───────────────────┘
                                      │
          ┌───────────────────────────┼───────────────────────────┐
          │                           │                           │
   understand_goal              compose_plan                 verification
   + capabilities              + state.py                   + value_match
          │                           │                           │
          └───────────────────────────┴───────────────────────────┘
                                      │
                    ┌─────────────────▼───────────────────┐
                    │     Platform shell (Tauri/Rust)        │
                    │  AX · capture · TCC · target app       │
                    └───────────────────────────────────────┘
```

**Intentional deferrals**

- Full RPA / auto-type / auto-click.
- Cloud-only tutoring (local-first remains default).
- Scenario-specific IRCTC hacks (keep `train_journey` intent + capabilities).

---

## Metrics dashboard (product health)

| Metric | Phase 0 target | Phase 2 target |
|--------|----------------|----------------|
| Time to first instruction (P95) | &lt; 15s | &lt; 8s |
| Lesson start failure rate | &lt; 15% | &lt; 8% |
| Steps completed per lesson (median) | ≥ 2 | ≥ 4 |
| Mismatch recovery success | measure baseline | ≥ 60% |
| Permission grant completion | ≥ 70% | ≥ 85% |
| Crash-free sessions | ≥ 99% | ≥ 99.5% |

---

## Risk register

| Risk | Mitigation |
|------|------------|
| TCC friction kills activation | Wizard, CDHash messaging, signed/notarized build |
| Heavy web AX (IRCTC) too slow | Time budget, truncation, frame fallback sparingly |
| False verification erodes trust | Adversarial tests; mismatch-first UX |
| Model hallucinates controls | Allowlist labels from AX; empty plan → honest error |
| Stale bundled backend | Port kill + build_id check (shipped) |
| Scope creep into RPA | Product principle + safety stops in compose |

---

## Suggested immediate next sprint (from Phase 0)

1. Notarized / Developer ID `.app` + first-run permission wizard in command window.
2. Live IRCTC dogfood checklist (Safari, AX, full From→Search path).
3. CI job running `./scripts/e2e-smoke.sh --all` on every merge.
4. Opt-in local metrics file for lesson funnel (no PII by default).

---

## Related docs

- [STATUS.md](./STATUS.md) — what works in this build
- [ARCHITECTURE.md](./ARCHITECTURE.md) — technical ownership and loop
- [DECISIONS.md](./DECISIONS.md) — non-negotiable design choices
- [../README.md](../README.md) — run and test instructions
