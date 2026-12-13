# Migration Studio 1.6 — shipped system architecture

This is the authoritative architecture of the local browser application in `migration-studio/`. The separate root `src/api_migration/` CLI and phase documents describe earlier implementations. They do not establish the behavior or qualification of this app.

## Product boundary

A local, single-operator migration assistant: supply old/new OpenAPI 3.0 JSON and a Python snapshot; inspect findings; confirm one supported mapping; review the exact patch; approve it with a maintained test plan; separately authorize verification; export patch and evidence. It is not a general autonomous coding agent or hosted multi-tenant service. Source repositories are never overwritten by the app.

## Runtime components

| Component | Shipped responsibility |
| --- | --- |
| `static/index.html`, `app.js`, `styles.css` | Five-step Inputs → Impact → Review → Verify → Handoff workflow; uploads, review, explicit consent and scoped results |
| `server.py` / Workflow | stdlib ThreadingHTTPServer on 127.0.0.1; Host/Origin/CSRF and bounded body checks; revision control; candidate reconstruction; approval binding; local history and downloads |
| `engine.py` | Bounded contract comparison and source analysis; deterministic request/query mapping and candidate construction |
| `alias_analysis.py` | Straight-line, sole-use local dictionary aliases, at most two assignments |
| `shared_payloads.py` | Pure literal-dictionary helper proof; selected call-site expansion; narrow nonescaping literal-base `with httpx.Client(...)` resolution |
| `transport_migration.py` | Bounded unique-operationId GET-query → POST-JSON proposal |
| `response_mappings.py` | Explicit required primitive response mapping: identity or integer minor units ÷ 100 |
| `candidate_validation.py` | Separate validation of exact declared source spans, AST change, signatures, protected tests and compile-only checks |
| `model.py` | Optional provider proposal/explanation; one default attempt, explicitly selectable budget up to three; rejects results differing from the deterministic expected source |
| `isolated_verification.py` | Validates maintained unittest plan without execution; invokes fixed Linux worker with structured input; evaluates counts and changed-file execution observation |
| `isolation/worker.py`, `harness.py`, `restrict.py` | Qualification, fresh bubblewrap environments, seccomp before custom imports, time/memory/output limits and unittest execution |
| `response_verification.py`, registered request runner | Two distinct first-party HTTP fixture profiles; separate from custom isolated verification |

## Analysis and shared helper support

Old/new specs and 1–30 source files are validated and parsed without importing uploaded code. Each proposed edit carries old/new contract pointers, source spans and provenance. Source size is bounded to 256 KB; each contract to 512 KB, with structural budgets.

Version 1.5 supports a same-module top-level helper or an absolute `from supplied_module import helper` binding. It must be an undecorated synchronous function returning one literal dictionary (an optional docstring is permitted). Keys must be unique literal strings; values must be primitive constants or parameters, each parameter used exactly once in argument order. Calls use matching positional name/primitive arguments on one line. No defaults, annotations, computed values, nested wrappers, mutation, reflective access, function escape or ambiguous binding is accepted.

The patch replaces only the selected HTTP payload expression with its instantiated dictionary and renamed key. It never changes the shared helper definition. Existing callers and original helper tests retain their old behavior. The literal-base HTTPX Client profile permits a single nonescaping `with httpx.Client(base_url=...) as client` in a function, with literal base_url/trust_env/timeout options; relative request paths must match the operation and declared origin. Prefix bases, custom transports and escaping instances remain manual review.

This is a bounded static proof, not whole-program Python analysis. Dynamic runtime mutation outside the modeled patterns is not established safe. Request-key meaning remains a human decision. General SDK clients, helper chains, composed schema migration, auth changes, arbitrary response conversions and live dependency verification remain outside this profile.

## State and authorization

State is one JSON file per run under `.state/`, written with temporary-file replacement. An OS lock prevents a second app owning that state directory; an in-process RLock serializes workflow actions, including verification. This is not a durable job queue: verification is synchronous, there are no worker leases, cancellation API or resumable background jobs. A state directory is capped at 200 runs. SQLite/PostgreSQL are future options, not current dependencies.

Every mutation supplies the current revision. Stored inputs, candidate reconstruction, semantic mapping, test plan and verification identities are checked on reads. Approval binds the exact candidate, mapping and saved plan. Replacing tests, changing mappings, rejection or review feedback invalidates relevant approval/results. Execution requires separate consent and a fresh real isolation qualification.

The event hash chain and object hashes detect inconsistent edits/corruption. They are not signatures or authenticated operator identities. Anyone able to rewrite the state and recompute hashes can forge a consistent record.

## Verification modes and verdicts

| Mode | What runs | Passing export |
| --- | --- | --- |
| Registered request HTTP fixture | Exact first-party original/old, original/new, candidate/new; four cases | `passed_declared_sample_checks` |
| Registered response HTTP fixture | Exact two-file first-party client/service, six cases and fixed expectations | `passed_declared_sample_checks` |
| JSON response examples | Mapping interpreter on supplied JSON; no application code | `passed_mapping_examples_only` |
| Custom offline unittest | Original and candidate in separate qualified Linux environments, same protected tests and environment | `passed_supplied_isolated_checks` |

Registered comparisons require the named cases to finish in all three stages, with consistent totals and exit codes. The unchanged client must fail on the new contract for the expected reason (the old request key or missing legacy response field). A timeout, incomplete report or unrelated exception cannot demonstrate a repair.

Custom checks require a complete passing candidate suite and observation of every changed file and declared call line. A separate `regression_demonstrated` flag requires the same test identities on both sides and failures tied to affected calls or a missing key at a mapped response read. Skipped tests, discovery problems, unrelated errors and both versions passing cannot establish a repair. A passing candidate alone only describes its own checks.

The harness records successful tests, assertion failures, execution errors, discovery errors, skipped tests and expected or unexpected outcomes separately. Observing a line does not prove branch coverage or that the assertion checks the intended behavior. Tests and application share a Python process, so these observations cannot establish correctness against deliberate test evasion.

## Isolation and deployment

Windows uses the existing WSL2 distribution named Ubuntu, Python 3 and bubblewrap. Linux x86-64 uses the same fixed broker directly. The portable Windows runtime alone does not enable custom execution. Missing qualification blocks custom code with no Windows/host fallback. No cloud source upload is required for custom checks.

The broker first probes Bubblewrap with `--unshare-all`. Only a `NETLINK_ROUTE` socket error during loopback setup triggers a second trusted probe. On that path, util-linux `unshare` creates a private network namespace with loopback down and Bubblewrap creates the remaining namespaces. All 23 named checks must pass. The report records the selected launcher in `network_launcher`. Each comparison starts fresh with that launcher. Before importing project files, the harness checks that its network namespace differs from the broker's. A failed project test never triggers a retry with another launcher.

The worker mounts source/tests/harness/vendor read-only, hides host homes and Windows mounts, clears environment, drops capabilities and uses UID/GID 65534 with separate namespaces. Irreversible x86-64 seccomp denies sockets, process/thread creation, exec and namespace escape. Each comparison has 384 MB address space, 5 CPU seconds, 2–20 seconds wall time, 32 MB scratch, 8 MB per-file writes and bounded output. Limits are per process, not cgroup accounting. Kernel/WSL, bubblewrap, Python, trusted controller/harness and bundled dependencies remain trusted.

## Evidence and links

See [security](SECURITY.md), [current support](SUPPORT.md), [run guide](README.md) and [qualification](QUALIFICATION.html). Current interface evidence is under `evidence/v1-6-*`; the earlier complete engine qualification remains under `evidence/v1-5-*` in the repository. Synthetic regression results do not establish production migration accuracy or live-provider availability. Model unit checks use mocked providers unless separately stated.

## Interface structure (1.6)

The vanilla browser UI uses a navy navigation shell, a restrained teal action color and shared spacing/type/control tokens in styles.css. Your own project is the primary entry; synthetic examples are a collapsed secondary choice. Contract and source editors use progressive disclosure, while file state and the next action remain visible. Navigation locks depend on actual saved state, not the selected page; completion markers reflect recorded decisions rather than guessed progress.

Maintained test previews, plan identity, advanced JSON and execution are separated. Registered fixture checks, custom isolated tests and JSON-only examples retain separate consent and verdicts. The workspace guide uses a native dialog. Search filters saved migration names locally. Form controls are disabled during requests; validation opens the relevant editor and restores focus after unlocking. Disclosure state is retained across same-view rerenders. Draft inputs and test content remain in browser memory until explicitly saved; no automatic repository apply or provider transmission is added.

DOM interaction checks use development-only jsdom against the actual local API and WSL worker. They are not visual CSS/layout, native file-picker or screen-reader qualification. Node/jsdom are not runtime dependencies of the app.

## Development extension

See [Codebase Explorer](EXPLORER.md) for the optional static graph, advisory evidence and consent-based loopback summary service.
