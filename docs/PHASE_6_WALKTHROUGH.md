# Phase 6: making the verified engine usable by another engineer

Phase 5 gave us the engine: reviewed mapping, controlled candidate, exact approval and isolated behavioral evidence. Phase 6 puts that engine behind a local review interface. The goal is one complete, understandable workflow an engineer can operate without asking the author which command or artifact comes next.

The supported migration remains one approved top-level literal request-key rename in the registered synchronous HTTPX profile. The demonstration changes `customer_name` to `customer_display_name`; the value, endpoint and response contract remain unchanged. Reporting additional changes does not mean the candidate builder supports them. Unresolved coverage, ambiguity or unsupported edits block this profile.

## 1. Start with the boundaries, then choose the interface

I considered a new FastAPI/React application and a small standard-library server with static HTML/CSS/JavaScript. I chose the latter because the hard part here is preserving the existing review and verification guarantees. Another frontend build chain, service dependency and API framework would add installation work without improving this local workflow. Python already includes HTTP serving, SQLite, threads and ZIP support. The runtime still needs the existing pinned `jsonschema` dependency.

The server binds only to `127.0.0.1`. One repository is registered by the operator at startup. The browser can request an analysis or act on an existing run; it cannot submit a repository path, shell command, patch text or model instruction. A second process cannot use the same active workspace. This operating model is deliberately local and single user.

`launch_workbench.py` inserts this checkout's `src` path before importing the package. That removes the import-path mistake that caused earlier ModuleNotFoundError failures. It also gives an actionable message when the project environment is missing. Its `--open` option opens the session URL; it never approves a mapping automatically.

## 2. Make state durable before adding buttons

The browser is a view. It cannot be the authority for whether a candidate has been reviewed. `workbench_store.py` stores runs and events in SQLite, using transactions and a revision number. SQLite was chosen over one mutable JSON file because each action needs an atomic decision: read the current revision, confirm the stage, reserve the action and record its event together.

The normal stages are:

| Stage | Meaning | Next deliberate action |
| --- | --- | --- |
| analyzing | Snapshot and read-only analysis are in progress. | Wait or request cancellation. |
| analysis_ready | Evidence is available; no patch exists. | Approve a selected mapping and build. |
| building | Candidate creation or candidate approval is in progress. | Wait or request cancellation. |
| candidate_ready | A separate candidate and exact diff exist. | Review and approve the candidate. |
| approved | The exact candidate has been approved. | Request Linux verification. |
| verifying | The isolated comparison is in progress. | Wait or request cancellation. |
| completed | An executed report exists; inspect its outcome. | Read evidence or export. |
| failed / cancelled / interrupted | The action did not complete as intended. | Inspect the cause; start a fresh run. |

`completed` is a lifecycle stage, not a correctness verdict. A completed verification can report a non-verified outcome. The UI obtains its verdict from validated evidence, never by translating “job finished” into “patch worked.”

An action carries the revision the browser displayed. `Journal.start` checks it inside `BEGIN IMMEDIATE`. If two clicks arrive with the same revision, the first reserves the action and changes the revision; the second receives a conflict. Button disabling improves usability, but the transaction enforces the rule.

Only one active action is allowed across runs. A thread pool with one worker keeps expensive operations outside request threads. On restart, previously active actions become `interrupted`; they are not replayed. Completed committed records remain inspectable. The workspace lock is an OS lock released when the process ends, rather than a stale PID file that needs manual deletion.

## 3. Turn approval into a precise decision

There are two distinct review gates. The mapping checkbox means “this new request key should carry the same value.” The candidate checkbox means “I inspected this exact diff and approve checking this candidate.” Those decisions answer different questions and cannot substitute for each other.

When building, the browser sends `analysis_sha256`, `mapping_id`, `usage_id`, `actor`, `revision` and an explicit `reviewed: true`. The server rejects missing confirmations and fields that do not belong to the action. The manager compares the report hash and uses the existing frozen `MappingApproval`; the Phase 4/5 planner then checks mapping semantics, source spans and allowed edit boundaries.

The report hash covers exact bytes. Reformatting JSON changes those bytes and requires another review. The candidate approval covers a different digest: the canonical candidate context including its source, contracts, configuration, environment, fixture and candidate identity. The browser does not decide what constitutes a valid patch.

Both the live registered repository and stored original snapshot are re-inventoried before actions. Changes after analysis produce a conflict. Background work rechecks freshness before committing its result. This avoids silently applying a reviewed decision to a different source tree.

## 4. Preserve committed artifacts when cancellation races with approval

This was an important implementation choice. Mutating the displayed candidate bundle by adding an approval file could leave that bundle looking approved even if cancellation won the journal transaction. Instead, candidate approval first copies the bundle into a new directory, validates and writes approval there, then commits the new directory reference.

`Journal.finish` checks cancellation before publishing result data. If cancellation won, the old unapproved bundle remains the committed view. The cancelled action's uncommitted working directory may remain for investigation, but it is not presented as an approved result or included through a committed bundle reference. This is tested with a controlled pause inside approval, cancellation through HTTP, and a final assertion that the visible candidate remains unapproved.

Cancellation is cooperative. A request records intent immediately; bounded operations may take time to stop. A restart never treats unfinished work as success. This does not promise instant termination of every filesystem operation.

## 5. Reuse the actual verifier and derive the displayed outcome

The workbench calls the existing `verify_candidate`; it does not implement an easier UI-specific test runner. Its cancellation callback reads journal state. The Linux verifier runs the original against old and new local APIs, then the approved candidate against the new API. Each combination includes unit and behavior checks, producing six check groups.

The essential distinction is visible in the supplied fixture: ordinary unit tests can still pass while the original integration fails against the new API. The approved request-key patch must restore the declared behavior. The expected successful outcome is VERIFIED_PATCH within the registered case set and environment, not universal proof of correctness.

When displaying a stored result, `Workbench.view` checks the verification export, validates the report schema, and recomputes its verdict with `assess_verification`. Corrupted candidate artifacts or inconsistent verification records yield VERIFICATION_INCOMPLETE and block export. A green badge is never restored merely from a saved string in SQLite.

Windows supports analysis, mapping review and candidate approval. It does not provide the qualified isolation profile, so the server rejects verification requests there. Linux platform detection merely allows requesting verification; the isolation doctor must still succeed. There is no host-execution fallback.

## 6. Build a UI that explains the next decision

`index.html` defines four panels: Impact, Candidate, Verification, and Artifacts/history. `app.js` renders server-provided evidence and sends explicit decisions. `app.css` provides responsive desktop/mobile layouts. There are no remote scripts, fonts, analytics or model calls.

The Impact panel shows structural changes, proposed mappings, source snippets and call context. Unsupported or ambiguous evidence remains visible and prevents building. The help text explains why a build is disabled. Selecting another mapping or source clears the confirmation.

The Candidate panel displays the exact patch and candidate identity. Its approval checkbox starts unchecked. The Verification panel distinguishes approval from executed evidence and shows all six check groups, actual outcomes and limitations. Artifacts/history offers allowlisted downloads and chronological audit events.

Polling occurs while an action is active. Responses from an old selection are discarded; overlapping refreshes are coalesced. A changed report or candidate-context digest clears the matching checkbox. All untrusted text uses DOM `textContent` rather than HTML insertion. A browser test enters an HTML-looking reviewer label and confirms it remains literal text.

The session token starts in the URL fragment, is moved to sessionStorage and removed from the address bar. API requests carry it as a bearer header. The server checks Host, Origin, content type, body size, allowed fields and action revision. It sends restrictive CSP, no-store and referrer policies. These measures reduce accidental cross-origin access; they do not turn a local actor label into shared-service authentication. Malicious same-user processes and compromised browser extensions remain outside this profile.

## 7. Export the evidence, not just a success screenshot

Artifact downloads accept registered artifact IDs rather than arbitrary paths. `checked_path` applies filesystem boundaries. A full review ZIP includes the committed analysis, bundle, verification and a review record, plus a manifest of paths, sizes and SHA-256 hashes. Export is blocked while work is active or artifact checks fail.

`review-export-check` reads that ZIP without extracting it. It rejects unsafe paths, duplicate entries, oversized content, encrypted files, symlinks and manifest mismatches. This is an integrity check, not a digital signature: someone who can replace all local artifacts can replace their manifest too.

The review snapshot is captured before the export audit event is added. That means the downloaded review record describes the state being exported; subsequent history includes the export event. The original consumer remains unchanged throughout.

## 8. Qualify the implementation through independent layers

The release includes tests for journal behavior and actual HTTP requests, an actual Linux HTTP workflow, a browser workflow, and the pre-existing engine regressions. The browser test uses a real Chromium page; it clicks both review gates, runs verification, downloads the ZIP, checks literal text rendering and checks mobile overflow. Optional Playwright is a development test tool, not an application runtime dependency.

To reproduce the browser test in a prepared Linux checkout:

```bash
CONTROLLER_PYTHON=/path/to/controller/python \
REVIEW_TEST_WORKSPACE=/path/to/fresh/browser-review \
PLAYWRIGHT_MODULE=/path/to/node_modules/playwright \
node tests_browser/check_workbench.cjs
```

Set `REVIEW_PRIVATE_PROC=1` only in the qualified temporary VM that requires `tools/vercel_private_proc.sh`. Supply its actual controller Python path. Browser system dependencies must also be installed. The harness restricts page requests to loopback and records unexpected requests/errors. Its screenshots are temporary internal layout checks, not release evidence.

The Windows managed-runtime HTTP test route was stopped by automatic approval review because of an unexpected external telemetry connection with an unknown payload. That route was not retried after rejection; qualification moved to the temporary isolated Linux environment. Windows native HTTP/browser qualification is therefore not claimed. The earlier Windows engine qualification remains historical evidence, not evidence of a Phase 6 Windows UI run.

## 9. What completion means, and what remains

Phase 6 completes the local review path for the registered profile: startup, analysis, evidence inspection, two explicit review decisions, actual isolated verification, durable history and checked exports. The original input is preserved. Failures, stale inputs, cancellation and interruption remain distinct from verified success.

This is not yet a broadly deployed production service. Shared authentication/authorization, authenticated audit signatures, distributed workers, retention/backup operations, public hosting, cross-user isolation, broader migration types, native Windows UI qualification and independent user pilots remain outstanding. The current deterministic patcher does not become an LLM agent merely because it has a browser interface. Those are separate engineering and evaluation tasks.

See `phase6-evidence/` for the actual qualification results and `PHASE_6_START_HERE.md` for startup and troubleshooting. The code appendix in the delivered explained document contains the complete new implementation files so the behavior above can be traced directly to source.
