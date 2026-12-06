Current implementation status: local release 0.8.0; see [the release walkthrough](PHASE_7_8_WALKTHROUGH.md) and [operations](RELEASE_OPERATIONS.md). The original design/status wording below is historical; current qualification is scoped to the registered request-key rename profile. Shared hosted security and real-engineer pilot evidence are not claimed.

# Product contract

Status: accepted Phase 1 design, version 0.1. Runtime behavior remains unimplemented and must earn qualification in later phases.

## User and outcome

The first user is a backend engineer maintaining a Python service with an external REST integration. They have the old/new API contracts, access to source, and a reproducible fixture or staging test environment. They want a proposed migration they can review, reproduce and reject when needed.

**Goal:** connect API changes to affected consumer code, generate controlled patches and report whether declared behavior passes under a recorded environment. A result must communicate remaining uncertainty. Passing tests is evidence within a scope, never a universal correctness certificate.

The initial operating model is local, with one active run and no automatic repository writes. A later single-organization installation must add authentication, project authorization, operational persistence and worker controls before exposure. Public multi-tenant arbitrary code execution is outside the first release.

## Example that drives the design

The old invoice API accepts `customer_name` and returns `id`. The new version accepts `buyer_name` and returns `data.id`. Explicit migration notes confirm the rename. The application must still return the correct invoice identifier and propagate provider rejection. Updating the request alone may produce HTTP success but leave response processing broken. This forces us to check downstream behavior.

A second example changes `amount` to `amount_cents`. Contract differences alone cannot prove the intended conversion. Without authoritative guidance or a recorded engineer decision, request review. When guidance exists, behavior cases must check the converted value, not merely the new field name.

## Product requirements

| ID | Required behavior | Source of acceptance evidence |
| --- | --- | --- |
| P1 | Preserve original repository bytes. | Snapshot and candidate identities; Phase 2 filesystem checks. |
| P2 | Report contract differences and affected usages with pointers and source spans. | Phase 3 reviewed impact corpus. |
| P3 | Report candidate and unresolved usages instead of hiding analysis gaps. | Coverage records; unresolved paths block affected verification. |
| P4 | Obtain explicit migration intent for ambiguous mappings. | Confirmed mapping and guidance reference. |
| P5 | Limit proposed changes to allowed existing Python source. | Patch policy and review in Phase 4. |
| P6 | Bind approval to source, candidate, contracts, environment, fixture, guidance and configuration. | Context identity and approval tests. |
| P7 | Require complete old/new comparisons and behavioral cases for verified repair. | Result matrix, manifest and reference policy. |
| P8 | Surface missing checks, timeouts and provider failures as distinct outcomes. | Negative conformance cases and later failure injection. |
| P9 | Keep source/model egress disabled until explicitly enabled. | Configuration and security checks. |
| P10 | Make the outcome reproducible and its limits readable. | Report, artifacts, environment identity and later fresh-machine exercise. |

## Core workflow

Validate reviewed project configuration and filesystem boundaries; snapshot input; prepare an isolated environment; run old consumer against old and new APIs; analyze changes and usages; resolve intent; propose a candidate; review its exact diff and context; approve checking; run the candidate against the new API; derive the outcome; export evidence. No automatic merge or production mutation occurs.

Non-empty changes do not imply repair success. Missing checks do not imply failure of application behavior: they imply insufficient evidence. No observed regression does not prove that the consumer is unaffected outside the declared cases.

## Release progression

Phase 1 specifies and checks contracts. Phase 2 implements reproducible execution. Phase 3 qualifies read-only analysis. Phases 4–5 deliver controlled repair and independent verification. Phase 6 makes it usable without its author. Phase 7 qualifies security and integrations. Phase 8 establishes reliability and real-engineer pilot evidence. Security and documentation work begin now rather than waiting for their qualification phase.

## Non-goals for the initial release

No universal API repair, no inferred business conversions without evidence, no production writes, no automatic merges, no public anonymous code execution, no arbitrary model shell tool, no unsupported features labelled supported, and no claim that code or security has been qualified merely because these documents exist.

## Success measures

Track impact precision/recall against reviewed cases, accepted/rejected patches, engineer correction effort, misleading verified outcomes, reproducibility failures, time/cost and recovery success. Set operational objectives after measuring representative repositories. Any misleading verified outcome blocks that release until investigated; zero observed events in a small corpus does not establish zero risk.
