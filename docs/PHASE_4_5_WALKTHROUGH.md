# Phases 4 and 5: from reviewed evidence to a verified candidate

The registered request-rename workflow has completed actual Linux qualification. The guarantee is deliberately bounded: one approved top-level literal request-key rename, a registered synchronous HTTPX consumer and controller-owned behavior cases. It is not a universal migration engine, a model-driven repair system, or a hostile multi-tenant service.

## 1. Establish one migration across the entire pipeline

The historical Phase 2 fixture changes both request and response shapes and uses urllib. The Phase 3 analysis fixture also changes its endpoint and response key. A request-key-only patch cannot repair either full migration. Instead of altering their meaning, I added `examples/request-rename-repo`: the old API accepts `customer_name`, the new API accepts `customer_display_name`, and the endpoint and response structure stay the same.

The consumer is a small HTTPX library function. Its transport calls `build_payload`; an unrelated dictionary elsewhere contains the old key. The trusted runner invokes the library entry point inside isolation. Dependencies are pure Python wheels with exact versions and SHA-256 pins. The controller's Windows/Linux validator wheels are a separate wheelhouse from these consumer dependencies.

## 2. Validate approval without treating it as authentication

`approvals.py` validates the frozen record and the exact report bytes, then resolves mapping and usage IDs uniquely. It rejects ambiguous mappings, unconfirmed usages, different operations, unsupported nesting, mismatched pointers, schema changes and references to the added field instead of the removed field.

The selection helper takes an already schema-validated report dictionary, avoiding repeated parsing. `MappingApproval` records the reviewed decision; it does not authenticate the reviewer. Candidate approval is separate and binds the exact candidate hash and context after the diff exists. This is a local operator workflow. Shared-service identity and authorization remain future work.

## 3. Plan one precise edit

`planning.py` checks the current analysis-input manifest and the full bounded repository inventory. The explicit `migration-policy.json` selects the deterministic strategy. This separate versioned workflow preserves the older model-repair policy rather than enabling a fake model or silently weakening its requirements.

The planner parses ASTs without executing the consumer. It matches the approved line/column range to a string node used as a dictionary key, checks its decoded value, rejects collisions and dynamic dictionary expansions, and records an exact byte edit. The plan contains the original file hash, byte offsets, expected bytes and replacement bytes, plus full snapshot identities.

Text replacement was rejected because identical names can appear in unrelated code. Whole-AST rewriting was avoided because it can unnecessarily reformat a file. ASTs locate the key; byte replacement changes only its literal. UTF-8 byte columns and CRLF preservation have dedicated tests. Unsupported encodings and literal forms fail explicitly.

## 4. Build and inspect a separate candidate

`migration_files.py` provides bounded inventories and exact-byte identities. It rejects links, reparse points, hardlinks, special files and unsafe paths. Windows Python 3.12 stat/fstat expose legacy ctime differently; the portable reader uses explicit birthtime identity on Windows and ctime on POSIX. This is not an adversarial filesystem-race security proof. The Linux worker uses the existing descriptor-based isolated preparation/execution machinery.

`candidates.py` regenerates the plan, checks the full original snapshot, applies the byte edit to a separate copy, parses changed Python, and publishes a new bundle only after inventory checks pass. It never edits the input consumer. Inspection reconstructs the expected candidate and displayed diff. Extra edits, missing protected files, changed plans and deceptive diffs are rejected. Failed staging trees remain identifiable and are not completed candidates.

An explicit local candidate approval records the reviewer identifier, candidate hash and context hash. Editing the candidate afterward invalidates approval. The first-party demo has a deliberately explicit `--approve-fixture` flag; it does not automatically approve arbitrary user repositories.

## 5. Observe behavior independently

`verification.py` runs the original against old and new APIs, then the approved candidate against the new API. Each phase runs project checks and behavioral checks in fresh workers. Offline dependency preparation occurs inside isolation. The qualified runtime fingerprints the interpreter, controller, dependencies, harness, sandbox tools and execution policy.

`check_rename.py` runs the controlled API outside the evaluated consumer process and observes actual HTTP requests. The consumer is restricted before its source is loaded by `exec_rename.py`. The controller compares both application output and API-observed method, path, payload values and status against trusted expectations. Correct printed output without an HTTP request fails. Two fixed customers, a rejected amount and a fresh controller-generated customer prevent a single hard-coded happy-path result from satisfying the cases.

The verdict requires complete registered case sets, no skipped cases, a reproduced rename-specific regression, matching source/environment/fixture identities, intact inputs and dependencies, current candidate approval and successful candidate behavior. Timeout, malformed observations, cancellation, incomplete setup and unexplained baseline failures cannot produce VERIFIED_PATCH. The version 0.5 verification schema is separate from the legacy evidence contract and the static analysis report. Raw Phase 3 findings are preserved rather than relabeled as executed proof.

## 6. Qualify the actual environment

The Windows session could test source planning and policy but could not run WSL. I provisioned a temporary Vercel Linux x86-64 sandbox under the existing `nightshift-ci` project. It runs Ubuntu 26.04.1, Python 3.12.16, bubblewrap and util-linux namespaces. The full doctor passed nine probes: read-only source/root, hidden host workspace, denied fork and egress, clean environment, private PID/network namespaces and reachable fixture loopback.

The cloud VM initially rejected a nested proc mount. A private outer mount/PID namespace with a fresh proc filesystem resolved that restriction. The inner worker still creates its own namespaces, drops capabilities and applies seccomp/resource limits. A UV Python alias also needed to resolve directly to the versioned interpreter mounted inside the worker. No host-execution fallback was introduced.

`test_linux_migration.py` actually reproduced and repaired the integration, rejected an evaluated consumer that printed expected output without making HTTP requests, and exercised cancellation. The 40 existing Phase 2 Linux tests also passed. `tools/qualify_linux.py` records current logs and readiness, rather than relying on historical results.

## Results and remaining scope

The qualification passed 129 Python tests: 11 approval, 36 Phase 3, 39 planning/observation/policy, 40 existing Linux execution, and 3 actual Phase 5 integration tests. The 37 Node regressions and 20 schema cases passed. Fabricated verdict vectors are labeled policy tests; they are distinct from actual worker runs.

The demonstration changes only the approved `customer_name` key to `customer_display_name`; the unrelated dictionary remains unchanged. Original source, tests, contracts and dependency locks remain unchanged. Inspect the actual candidate patch, verification JSON and logs in the accompanying evidence export.

Phase 5 is complete for this registered local profile. Broader API changes, nested-key edits, async adapters, external repositories, multi-edit planning, model proposals, shared authentication, stronger resource accounting and broader security qualification require further implementation and evidence.

The sandbox is temporary. Automatic approval review rejected persistence plus an exposed transfer port because of ongoing cost/network exposure; neither was enabled. The source and evidence are delivered separately from the sandbox's lifetime.
