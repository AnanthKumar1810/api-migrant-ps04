# Architecture decisions

## Phase 2 additions — 5 December 2026

| ID | Decision | Evidence and consequence |
| --- | --- | --- |
| ADR-13 | Qualify a native Linux namespace backend instead of assuming Docker is installed. | Docker absent; unshare/bubblewrap filesystem, network and PID probes passed. Local Linux x86-64 only; no host fallback and no OCI-image claim. |
| ADR-14 | Use jsonschema directly for the first Python runtime contracts. | It validates the already-published schemas without a second hand-maintained Pydantic model tree. Python outcome/reason behavior matches 29 JS reference vectors. Typed API models may be introduced later with the same conformance obligation. |
| ADR-15 | Keep execution baseline-only in Phase 2. | Actual original integration passes old fixture and fails the new fixture. Analysis coverage is deliberately unresolved, so outcome is NEEDS_REVIEW; no repair claim. |
| ADR-16 | Require a registered result adapter and offline pure-wheel lock. | Avoid treating arbitrary printed messages as test evidence or running unreviewed build scripts. Current support is invoice fixture + unittest. Broader framework/dependency profiles require separate qualification. |

The entries below retain the original Phase 1 rationale and historical status. Where Phase 2 supplies implementation evidence, consult PHASE_2.md and the release validation output.

Each decision is accepted for Phase 1 design. Revisit based on evidence rather than treating it as the only possible architecture.

| ID | Decision and alternatives | Why selected | Revisit when |
| --- | --- | --- | --- |
| ADR-01 | Local-first; alternatives: single-org hosted or public SaaS first | Deliver value with source custody and a bounded execution surface before multi-tenancy | Pilot users need centralized operation and isolation is qualified |
| ADR-02 | Modular Python core and separate workers; alternatives: one agent script or microservices | Separate trust/responsibility without distributed-system overhead across every module | Independent scaling or operational ownership becomes measured need |
| ADR-03 | JSON Schema contracts; alternatives: prose only, Python-only models, dual hand-maintained types | Machine-readable interoperability and examples; Python runtime later conforms to one published boundary | Contract evolution reveals missing semantics; publish a new version rather than silently diverge |
| ADR-04 | JSON config first; alternatives: YAML or Python executable config | Strict parsing and validation, no executable config or YAML tag behavior | Users need YAML and a safe parser/profile has tests |
| ADR-05 | Pinned existing diff adapter; alternative: write full OpenAPI differ | Contract diffing already exists; focus on consumer impact and verification | Adapter compatibility/diagnostics are demonstrably inadequate |
| ADR-06 | Structural source analysis plus explicit unresolved coverage; alternatives: regex only or full program proof | Handles meaningful wrappers while acknowledging Python's dynamic behavior | Reviewed real failures justify deeper analysis or runtime instrumentation |
| ADR-07 | Model proposes; deterministic policy/evaluator decide; alternative: model judges its own repair | Avoid self-declared success and unchecked authority | Additional agent roles demonstrate measured value without weakening boundaries |
| ADR-08 | Existing + behavioral checks; alternatives: HTTP 200 only, generated tests only, manual review only | Protect application meaning and keep independent expectations | New integration needs additional declared behavior; never remove the independent layer |
| ADR-09 | Approval binds full context; alternative: approve diff alone | Environment, guidance or fixture changes can invalidate the same-looking patch | Workflow friction suggests better presentation, not weaker identity |
| ADR-10 | SQLite for local; transactional shared database before multiworker hosting | Simple local operations with a migration path | Shared workloads need concurrency/availability; qualify migrations first |
| ADR-11 | Python 3.12 and separate sync requests/httpx adapters; alternatives: urllib-only or all clients at once | Useful professional compatibility with testable boundaries | Pilot corpus establishes demand for another runtime/client |
| ADR-12 | No secrets/model egress by default; alternative: turnkey cloud account configuration | Avoid transmitting source accidentally before operator policy exists | User explicitly configures an allowed provider and disclosure |

## Runtime and provider choices deliberately left open

Do not choose a model from marketing claims or pin an untested container image in a specification. Phase 2 must qualify a real Python image, dependency/environment build and runner compatibility; Phase 4 must compare a configured model on the migration corpus under fixed budgets. Those decisions get measured ADR updates. Phase 1 has no provider account, image digest or performance claim to invent.

## Superseded assumptions

This package supersedes the earlier brief where it used a two-day sprint, an urllib-only consumer, stdin/stdout as the only project interface and a small synthetic benchmark as a release gate. The new eight-phase product roadmap remains the governing structure. The old brief is preserved as historical research. No schema/config/runtime feature is claimed complete merely because it appeared in that document.
