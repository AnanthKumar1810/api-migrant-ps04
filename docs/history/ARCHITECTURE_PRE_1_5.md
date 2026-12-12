Historical design and earlier CLI documentation; not the current Migration Studio architecture.

# Architecture and responsibilities

Choose a modular Python application with separately isolated execution workers. Start with one local job and SQLite; use a transactional hosted store such as PostgreSQL before shared concurrent service workers. Do not introduce microservices simply to create more components.

```mermaid
flowchart TD
  UI["CLI or review interface"] --> C["Trusted controller"]
  C --> A["Contract and source analysis"]
  A --> M["Bounded model adapter"]
  M --> P["Patch policy and candidate store"]
  P --> C
  C --> W["Isolated preparation and check workers"]
  W --> E["Trusted evidence evaluator"]
  E --> R["Reports and artifacts"]
  C --> S["Run state and audit events"]
  E --> S
```

## Why these boundaries exist

The interface requests actions; it does not decide success. Analysis links contract pointers to source spans; it does not prove all runtime paths are covered. The model proposes interpretations and edits; it cannot choose host commands or report authoritative success. The patch engine enforces editable scope and preserves the original. Workers execute untrusted code in bounded environments. The evaluator uses trusted expectations and identities, not consumer-written success messages.

Preparation and checking are different trust operations. Locked dependency installation may execute build code and may need a narrow network allowlist; it therefore runs isolated too. Verification uses a prepared environment with fixture-only connectivity and no production credentials. The trusted controller has model credentials when enabled; the untrusted worker does not. A future GitHub writer receives only the permissions it needs, separately from execution.

## Component interfaces to implement later

| Port | Input | Output | Owner |
| --- | --- | --- | --- |
| Snapshot service | Reviewed root/configuration | Immutable inventory and source identity | Controller |
| Environment preparer | Lockfile, runtime, policy | Prepared environment identity or explicit preparation failure | Worker supervisor |
| Contract differ | Normalized old/new contracts | Changes, pointers, unsupported constructs | Analysis |
| Consumer analyzer | Snapshot, changes, support profile | Usages and unresolved coverage | Analysis |
| Model proposer | Bounded evidence, tool schemas | Proposal satisfying proposal schema | Model adapter |
| Patch applier | Proposal, original bytes, policy | Candidate/diff or rejected edit | Patch engine |
| Check runner | Source/environment/fixture/check IDs | Structured results and bounded artifacts | Worker |
| Evaluator | Controller records, manifest, checked artifacts | Derived scoped outcome and reason codes | Trusted evaluator |

## State and storage

Use immutable input/candidate artifacts and transactional state. Run updates need compare-and-swap revisions. Worker leases need expiry and heartbeat; eventual retry is safe only when side effects are idempotent. The execution journal records attempts, not an unjustified exactly-once promise. These behaviors are Phase 2 implementation work, not supplied by SQLite merely being selected.

Keep content-addressed artifacts separate from mutable run status. Resolve artifact IDs through run ownership, never arbitrary user paths. Write exports atomically, maintain retention and make missing/corrupt artifacts visible. A later shared deployment must authorize every run, log and artifact request.

## Tool boundary

Model tools will list/read accepted source, inspect change and usage records, propose bounded exact edits and read permitted development diagnostics. No host shell, dependency installer, Docker flags, credential reader or outcome-setting tool is exposed. Frozen evaluation expectations remain outside model context. They are not assumed secret from all code merely because the model cannot read them.

## Phase 1 limitation

JSON Schema validates shape. Reference semantics validate cross-record consistency. Neither proves that files match their declared hashes or that execution occurred. Phase 2 must implement actual hashing, artifact custody and worker supervision; Phase 5 must independently validate behavior. The controller must not accept arbitrary uploaded evidence as authenticated.
