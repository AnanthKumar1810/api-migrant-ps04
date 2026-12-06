# Phase 1 acceptance and traceability

Phase 1 is the product specification and architecture phase. It ends with reviewable contracts and checked semantics, not a running migration service.

| Gate | Evidence supplied | Remaining qualification |
| --- | --- | --- |
| Single user problem and outcome | PRODUCT.md P1–P10 | Pilot utility and demand in Phase 8 |
| Explicit support boundary | SUPPORT.md | Real adapter compatibility in Phases 2–5 |
| Architecture and component ownership | ARCHITECTURE.md | Worker and service implementation later |
| Versioned configuration and data contracts | Four schemas and four examples | Real parser/authorization/filesystem enforcement later |
| Unknown settings and unsafe widening rejected | Schema negative cases and semantic policy tests | Operator policy and runtime limits later |
| Approval/context and evidence rules defined | DATA_CONTRACTS.md and reference semantics | Actual hashing and trusted artifact custody later |
| Security boundary recorded | SECURITY.md | Threat controls exercised before external execution |
| Alternatives and reasons recorded | DECISIONS.md | Revisit against measured workloads |
| Understandable handoff | LEARNING_GUIDE.md and PHASE_2_HANDOFF.md | Execution implementation is the next task |

## Meaningful contract checks

Schema tests cover valid examples, unknown fields, string/boolean confusion, disabled baselines, optional required checks, path traversal/drive/backslash paths, zero-case minima, empty commands, raw credential fields, invalid outcomes and unsupported proposal operations. Reference tests exercise missing checks, stale approval, wrong run/source, inconsistent counts, substituted cases, skips, timeouts, partial repair, invalid old baseline, unresolved usages, empty changes, protected files, cancelled/provider states and self-declared success.

The test fixture builds **fabricated evidence records**, not Python execution. It intentionally simulates successful records to test conditions under which the reference policy would accept them. That is neither a live model run nor independent migration correctness evidence. The distributed example remains illustrative and incomplete.

## Commands

```text
node tools/check-contracts.cjs
node --test tests/contracts.test.cjs
```

Both must pass without skips. The first uses PowerShell 7.4+ Test-Json as an installed standards validator and checks local document links. The second uses Node's built-in test runner and the same schema cases. Missing prerequisites cause failure. No downloading of validator packages is required.

## Phase 1 review questions

Can a new engineer explain why a green HTTP response is insufficient? Can they identify which component may alter source and which may issue a verdict? Can they locate the support exclusions and determine whether the example is executable? Can they explain what becomes stale when a fixture changes? Can they start Phase 2 without inventing a conflicting configuration or outcome format? The learning guide and handoff are written to answer these questions.

## Phase 2 blocker distinction

Python is not installed on the execution PATH in this environment, and the migration runtime, Docker/image availability, fixtures and application code are not qualified. These are next-phase prerequisites, not evidence that the Phase 1 design is a production product. They must be resolved and exercised before any repository execution claim.
