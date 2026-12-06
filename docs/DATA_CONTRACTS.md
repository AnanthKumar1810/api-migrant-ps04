# Data and outcome contracts

The published records live in [evidence-bundle.schema.json](../schemas/evidence-bundle.schema.json), [proposal.schema.json](../schemas/proposal.schema.json) and [fixture-manifest.schema.json](../schemas/fixture-manifest.schema.json). They use JSON Schema Draft 2020-12 with closed objects, explicit required fields, typed numbers/booleans and local references. Unknown fields and string-to-boolean coercion are rejected.

## Records and ownership

| Record | Meaning | Trusted producer |
| --- | --- | --- |
| Context | Identity of every input that changes the meaning of verification | Controller |
| Snapshot | Immutable source inventory and revision | Snapshot service |
| Run | Stage, revision, stop reason, scope and evidence origin | Controller |
| Change | Contract difference and mapping provenance | Analysis, with confirmed guidance recorded separately |
| Usage | Source span, containing function and relevance status | Source analyzer |
| Proposal | Requested bounded edits | Model; always untrusted until policy checks |
| Candidate | Applied allowed edits and candidate identity | Patch engine |
| Approval | Actor approval of exact candidate and context | Review controller |
| CheckResult | Test phase, case IDs/counts, source/context and execution status | Trusted supervisor, corroborated by evaluator |
| Event | Ordered safe audit record | Controller |
| Report | Scoped outcome, reasons, limitations and artifact references | Trusted evaluator |

The bundle is a canonical summary for one run and selected candidate. A check ID can occur once per phase in this summary. The runtime journal must preserve superseded candidates and individual attempts separately; it must not overwrite failed attempts to make a summary look successful. Detailed attempt and authorization storage is Phase 2 design work behind the repository ports, not a fabricated implementation here.

## Identity and invalidation

Context contains SHA-256 values for source, effective configuration, old/new contracts, environment, fixture and migration guidance, plus policy version. Approval also records candidate hash. Changing any context value invalidates the old approval and evidence.

The hashing implementation is Phase 2. Contract: source identity covers sorted relative paths and exact file bytes with unambiguous length-prefix encoding; do not normalize line endings. Config identity covers the validated effective configuration with stable key ordering and explicit values, excluding secret values but including their policy references. Environment identity covers runtime image digest, dependency lock, platform, runner version and effective execution policy. Fixture identity covers trusted API behavior, case inputs, expectations and harness version. Guidance includes provider notes and recorded human mapping decisions. The serializer and algorithm version must be documented and tested before execution is qualified.

Each check names the source it actually checked: original source for old baseline/new original, candidate source for new candidate. An approval for candidate A cannot authorize candidate B. A copied bundle with plausible hashes is not authenticated evidence; the runtime must recompute files and protect artifact custody.

## Lifecycle

Normal progression: `created` → `validated` → `baselining` → `analyzing` → `proposing` → `awaiting_approval` → `verifying` → `completed`. Missing intent uses `awaiting_mapping`; supplying intent causes reanalysis under a new context. New proposal revisions invalidate old approval. All stages can terminate honestly with a completed stop reason or an incomplete report. The controller validates transitions and compares run revisions; schemas alone cannot enforce a history.

Stages describe progress. Outcomes describe the result. `awaiting_approval` is not `VERIFIED_PATCH`, and `completed` does not mean successful. No resuming work after terminal cancellation without a new run. Human waiting does not reset active execution budgets.

## Required verification matrix

For every configured check, execute old baseline, new original and new candidate comparisons as applicable. Each check's expected case IDs come from a trusted fixture manifest, not an assertion in model or consumer output. Collected counts must match observed IDs and the pass/fail/skip totals. Cases must meet both manifest coverage and configured minimums. Fixture readiness, exit code, source/context, timeouts and status all matter.

Old baseline must pass. New original must show a real case failure for a verified repair. Candidate must pass every required declared case with no skips or infrastructure failures. Project checks and behavioral checks both matter. A nonzero process exit without attributed case evidence is incomplete evidence, not automatically a demonstrated regression.

## Outcome precedence

First reject inconsistent/unauthenticated-scope records as incomplete. Illustrative evidence cannot verify. Then handle incomplete lifecycle and explicit stop reasons. Unsupported or ambiguous relevant changes stop for review. Require complete baselines. Valid old-baseline failure means `BASELINE_INVALID`. Unresolved mapping/coverage means `NEEDS_REVIEW`. With no candidate and all declared old/new cases passing, use `NO_CHANGE_OBSERVED`. A regression without a candidate is `PATCH_FAILED`. Missing approval means `NEEDS_REVIEW`; incomplete candidate checks mean `VERIFICATION_INCOMPLETE`; failed candidate behavior means `PATCH_FAILED`. Only the complete, nonempty approved repair qualifies as `VERIFIED_PATCH`.

| Outcome | Interpretation |
| --- | --- |
| `VERIFIED_PATCH` | Declared scoped behavior passed for this exact candidate/context. |
| `NO_CHANGE_OBSERVED` | No change needed in the supplied cases; not a proof of no impact. |
| `BASELINE_INVALID` | Original integration is not a valid starting point. |
| `NEEDS_REVIEW` | Intent, coverage, approval or unsupported-change interpretation needs attention. |
| `UNSUPPORTED` | Input exceeds the supported profile. |
| `PATCH_FAILED` | No acceptable repair for observed regression or candidate behavior failed. |
| `VERIFICATION_INCOMPLETE` | Evidence missing, inconsistent, stale, illustrative or interrupted. |
| `CANCELLED` | User cancellation completed. |
| `PROVIDER_ERROR` | Model service failed; no repair result invented. |

The executable reference is [contract-policy.cjs](../tools/contract-policy.cjs). Its unit inputs are fabricated records, including deliberately simulated executed records. It checks logical consistency, not actual execution or authenticity. Runtime code must enforce the same rules with real observations and stronger custody guarantees.
