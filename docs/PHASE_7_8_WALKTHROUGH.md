# Remaining implementation: security, integration and measured reliability

Phase 6 gave the engineer a usable local review flow. The remaining product plan calls for Phase 7 security/integration qualification and Phase 8 reliability plus real-engineer pilot evidence. This release implements the remaining local software and automated qualification. It does not invent the human pilot, claim a public multi-tenant service, or broaden the deterministic rename profile into a universal migration engine.

## 1. Strengthen archive handling before integrating CI

An export manifest tells us whether listed bytes match recorded hashes. It does not prove that a candidate was valid, that a report's green label follows from its checks, or who produced the archive. Treating a manifest-only check as CI acceptance would confuse those three questions.

`review_archive.py` therefore separates bounded archive parsing from semantic review validation. It reads one bounded compressed snapshot so the digest describes exactly the bytes parsed, rather than reopening a possibly changed path later. It rejects path traversal, Windows device names, trailing-dot paths, case collisions (including directory aliases), file/directory collisions, links, special files, encryption, duplicate entries and oversized content. It caps the actual decompressed reads as well as metadata. No uploaded Python code executes during validation.

The semantic gate reconstructs bounded data in a temporary directory using the checked relative paths. It runs the existing candidate inspector, verifies the approval, checks the verification-directory manifest, validates the report schema and recomputes its verdict. The candidate context and approval must match the executed report. Each log must match its recorded digest. The displayed diff/context in the review record must agree with the actual bundle too.

That last check found a real defect while implementing this release. Reading a patch with `read_text` normalized CRLF line endings. The candidate itself was intact, but the displayed review record lost its exact line-ending bytes. `Workbench.view` now decodes `read_bytes()` directly. Old exports with normalized display records should be regenerated; their hashes are not silently rewritten.

Archive writers create and validate a temporary ZIP, flush it, then publish through a same-volume hardlink that refuses an existing name. Removing the temporary name leaves one final link. Published archives use owner-only POSIX permissions; restored trees start in a private root directory. This avoids overwriting an output or exposing a half-written ZIP as a successful publication. A filesystem that does not support the publication operation fails explicitly.

## 2. Add a trust check without pretending it authenticates a person

For archives exchanged with CI, the default gate requires a detached HMAC-SHA256 receipt. The receipt binds the exact archive digest and a purpose/version to a separately trusted 32-byte key. `sealing.py` creates a new random key with exclusive creation; it never prints the secret. It rejects linked, incorrectly sized or, on POSIX, group/other-readable keys. Windows ACL protection remains the operator's responsibility.

HMAC was chosen because it is supported by Python's standard library and fits the current same-organization local workflow. It is symmetric: anyone holding the key can create receipts. It is not a digital signature, an authenticated engineer identity, non-repudiation or protection against a malicious authorized key holder. A public/shared service would need a separate identity, authorization, audit and key-management design.

`ci-check` verifies the trusted receipt and then semantic evidence. It defaults to rejection if the key/receipt is missing. A deliberately named `--allow-unsealed-local` mode allows the already-trusted local operator to use the same semantic checks without claiming producer authentication. No key sent by an unknown archive producer becomes trusted merely because it verifies that producer's archive.

The implementation also checks for an archive change between semantic validation and Git handoff. The receipt signs the hash of the captured snapshot; it never signs a second unvalidated read under the assumption that a path stayed unchanged.

## 3. Integrate with engineers' existing tools through reviewable files

`integrations.py` produces two useful artifacts without introducing remote write credentials. Static SARIF 2.1.0 describes affected source locations and unresolved coverage. It uses relative paths, generic messages, impact fingerprints and line numbers. Source snippets, absolute roots, raw notes, actor labels and logs are omitted. The output is validated against the official OASIS schema during Linux integration qualification.

SARIF is static-impact evidence, not a verified migration claim. It can still disclose relative filenames. It is not a general-purpose redactor for arbitrary source or logs. The official schema source is https://docs.oasis-open.org/sarif/sarif/v2.1.0/os/schemas/sarif-schema-2.1.0.json and is retained under `vendor/sarif/` for offline tests.

The Git handoff is a checked ZIP containing the exact verified patch, its bound context, a minimal static SARIF summary and instructions. It creates no production mutation, branch, commit, merge or pull request. The integration test uses real `git apply --check -p1`, applies the patch in a disposable checkout and confirms that its inventory is exactly the approved candidate while the original remains untouched. This is more useful evidence than merely checking that a patch file exists.

`ci/qualify.sh` and `tools/qualify_release.py` provide a provider-neutral CI entry point on a prepared, qualified Linux host. There are no newly granted GitHub token permissions or unreviewed external workflow writes. Teams can add this gate to their own existing CI and normal review process.

## 4. Close concrete local security gaps

The HTTP server now has a finite connection budget of 16 active request threads and a ten-second socket timeout. A request that announces a body and never supplies it cannot hold a worker indefinitely. Excess connections are closed; the service does not pretend to support unbounded local clients. The application remains a loopback single-user tool.

Duplicate Host, Origin, Authorization, Content-Length, Content-Type and Transfer-Encoding headers are rejected. Chunked action bodies remain unsupported, and conflicting framing cannot override the bounded JSON parser. Tests send actual conflicting headers, duplicate JSON fields, oversized bodies and incomplete bodies. Another test fills the connection budget and confirms that further work is refused.

`snapshot.safe_relative` now rejects portable reserved device names and trailing dots, not just traversal, absolute paths and unsafe characters. This rule is enforced consistently on Linux too so an archive accepted there cannot later turn into a Windows device path. Case-colliding directory names are rejected before materialization.

A conservative pre-copy source guard rejects common nested environment/key filenames and private-key markers before a workbench snapshot or candidate plan is published. Its error identifies the path without printing file contents. It is not a complete secret detector; clean migration inputs remain required.

Each workspace now records its registered repository. Reopening it against another repository fails instead of mixing histories under a different project label. Existing Phase 6 workspaces are bound to the operator's chosen repository when first opened by this release; no cross-user identity guarantee is inferred from that migration.

These are exercised controls for the declared local boundary. They do not qualify anonymous hostile uploads, shared hosted authorization, malicious same-user software or a public code-execution service.

## 5. Make recovery an operation, not a promise in documentation

`workspace_ops.py` adds stopped-workspace backup and restore. Backup acquires the same exclusive workspace lock as the server; it refuses a live owner. SQLite's backup API creates a consistent journal image. The snapshot excludes transient lock/WAL/shared-memory files and records bounded source/artifact bytes in a checked archive.

Restore validates paths and hashes, checks SQLite consistency and journal tables, and writes only to a new destination. It compares the restored inventory with the captured backup. Existing operator data is never overwritten or deleted. A failed restore can leave a partial new destination; it must not be used until a restore has succeeded. The original workspace remains intact.

The actual Linux integration test backs up a completed verified review, restores it, opens it with the same registered repository and validates a newly exported review. A separate test starts a real subprocess, commits an active journal record, exits abruptly, and reopens the journal. The record becomes interrupted with no committed result and is not automatically replayed.

Retention remains an explicit operator procedure: stop, make and test a private backup, then remove only a deliberately selected obsolete workspace through ordinary file management. The software does not run an unsolicited deletion job. Private backup contents can contain source and logs; a manifest is corruption detection, not producer authentication or a promise of verified cloud deletion.

## 6. Measure repeatability with declared cases

`tools/reliability.py` contains a versioned-in-source first-party corpus: six supported forms and six cases that must be blocked. Supported cases include CRLF, single quotes, a Unicode comment, a multiline dictionary and unrelated occurrences of the old key. Blocked cases include expanded dictionaries, colliding or duplicate keys, a dynamic key, unchanged contracts and incompatible field types.

Each case records its expected support decision, actual candidate-building decision, error, duration and original-preservation result. Acceptance precision and supported-case recall describe this small classification corpus only. They are not a measured recall claim over arbitrary production API integrations.

The harness then runs at least three complete Linux verifications with independently prepared run directories, records their contexts and behavior matrices, and checks that the context is reproducible. It records median and nearest-rank p95 elapsed time while retaining the raw durations. Three repeats do not establish a production latency SLO. A real cancelled verifier must report CANCELLED, not verified success.

The complete release qualifier runs the old engine suites, the Phase 6 review suites, the new portable operational tests, real HTTP adversarial tests, actual Linux integration tests and this reliability harness. It stops acceptance when a gate fails and retains logs. Small-sample success is useful regression evidence; it is not a universal zero-defect certificate.

## 7. Prepare the human evidence without manufacturing it

`pilot.py` validates consent assertions, pseudonymous aliases, bounded integer measures, allowed failure categories and exact archive hashes for completed tasks. An unsuccessful setup attempt can be recorded without an export, so the dataset does not discard early failures. Duplicate participant/export pairs are rejected. Aggregate reports label the data as self-reported; aliases are not independently authenticated people.

The release's actual pilot report is empty and says NOT_STARTED. Synthetic pilot measurements in unit tests live only in temporary test directories. They are not included as human observations in the release report. `docs/PILOT_PROTOCOL.md` defines a formative study, failure recording, facilitator boundaries and stopping rules.

Phase 8's human utility gate remains open until real engineers consent, perform the task and supply observations. Native Windows HTTP/browser qualification also remains pending because the previous managed Windows runtime test route was rejected over an unexpected telemetry connection. It was not bypassed; runtime qualification uses isolated Linux.

## 8. Follow the code in this order

| File | Responsibility |
| --- | --- |
| `review_archive.py` | Capture and bound ZIP bytes, reject unsafe paths, validate exact candidate and verification evidence. |
| `sealing.py` | Manage local receipt keys and detached HMAC verification. |
| `integrations.py` | Minimized SARIF and checked Git handoff. |
| `workspace_ops.py` | Locked backup and new-destination restore. |
| `pilot.py` | Validate and aggregate actual operator-supplied pilot observations. |
| `release_cli.py`, `manage.py` | Expose these operations with explicit arguments and failure exit codes. |
| `tools/reliability.py` | Run the labelled corpus, repeated real verifications and cancellation check. |
| `tools/qualify_release.py` | Orchestrate all automated release gates and preserve their evidence. |
| New tests | Exercise invalid inputs, evidence tampering, real Git, backup and process crash behavior. |

The delivered explained document appends the complete new implementation and test files. Actual results are in `release-evidence/`; historical Phase 5/6 evidence remains labelled as history. Read the final status before interpreting “implemented” as “piloted” or “production-qualified.”
