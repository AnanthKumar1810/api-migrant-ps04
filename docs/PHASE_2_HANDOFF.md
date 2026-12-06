# Phase 2 handoff: reproducible execution

**Implementation update:** this handoff has been implemented for the qualified local Linux profile in release 0.2.0. See [PHASE_2.md](PHASE_2.md), README and the actual validation output for supported behavior, evidence and remaining boundaries. The task table below is retained for traceability.

The next phase implements the execution platform defined here. Do not begin model repair or dashboard polish before real baseline execution works.

| Order | Task | Acceptance evidence |
| --- | --- | --- |
| E-01 | Resolve an actual supported Python runtime, package tool and Docker/sandbox capability; record versions and limitations. | A truthful readiness report; missing components fail visibly. |
| E-02 | Implement strict JSON config loading and the schemas/reference semantics in the Python core. | Run the Phase 1 conformance vectors; reject duplicate keys, coercion and unknown settings. |
| E-03 | Implement safe repository snapshot and hashing with read-only original artifacts. | Traversal, symlink/junction/race cases rejected; original bytes unchanged on every outcome. |
| E-04 | Build and pin the isolated preparation image and lockfile policy. | Clean repeated builds identify identical inputs; network policy and build-hook limits exercised. |
| E-05 | Build the invoice consumer, old/new mock API and immutable behavior cases. | Original passes old API, fails new API for the intended reason; changed inputs prevent hard-coding. |
| E-06 | Run reviewed checks in a fresh fixture-only worker, not on the host. | Structured results, case IDs, source/environment identity, fixture readiness and bounded logs. |
| E-07 | Add timeout, cancellation, resource/egress controls, cleanup and restart handling. | Failure injection leaves honest incomplete/cancelled outcomes and no persistent worker. |
| E-08 | Export an actual original-only evidence bundle and reproduce it in a fresh environment. | Hashes match artifacts; evidence origin becomes executed only after real observed execution. |

The invoice fixture should test a valid invoice, a different returned ID, and provider rejection. Unit checks and behavioral checks have distinct IDs. The fixture manifest is controlled outside consumer/model authority. Later model-generated tests may add cases but cannot replace trusted expectations.

Do not silently change the contracts when implementing. If a field or rule is insufficient, update the decision record, schema version as appropriate, examples and tests together. Record any deviations and actual environment limitations. The Python policy port must match reference vectors and add runtime guarantees that record-consistency checks cannot provide.

**First concrete session:** diagnose runtime availability, load/validate the configuration, and create the original consumer plus old/new API behavior. The exit milestone is real, repeatable failure reproduction under isolation. It is not a generated patch.
