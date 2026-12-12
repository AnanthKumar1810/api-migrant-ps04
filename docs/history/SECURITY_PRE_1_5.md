Historical design and earlier CLI documentation; not the current Migration Studio architecture.

Current implementation status: local release 0.8.0; see [the release walkthrough](../PHASE_7_8_WALKTHROUGH.md) and [operations](../RELEASE_OPERATIONS.md). The original design/status wording below is historical; current qualification is scoped to the registered request-key rename profile. Shared hosted security and real-engineer pilot evidence are not claimed.

# Threat model and controls

Status: specified, not runtime-qualified. No repository execution or external model use occurs in this package. Local use is the initial deployment boundary.

## Trust boundaries

Repository files, provider specifications, notes, dependency/build hooks, model output, test output and candidate code are untrusted. Reviewed configuration conveys operator intent but may contain dangerous commands; it is not automatically trusted because it came from a repository. Controller policy, fixture expectations and authorization decisions are trusted inputs that require protection.

| Threat | Required control | Qualification |
| --- | --- | --- |
| Path traversal, symlink or junction escape | Strict relative paths, root ownership checks, link rejection and race-resistant snapshotting | Lexical schema checks now; filesystem tests Phase 2 |
| Malicious dependencies/build hooks | Isolated preparation with limited egress and no production credentials | Phase 2 |
| Host or cross-job execution access | Fixed supervised runtime, no socket/host namespace, resource limits, cleanup; stronger sandbox before untrusted external workloads | Phases 2 and 7 |
| Prompt injection in source/spec/logs | Data is not authority; no arbitrary execution tool; schema and policy checks independent of model | Tool/data contracts now; adversarial runs Phases 4–7 |
| Source exfiltration | Egress disabled by default, explicit operator policy, model adapter source minimization and disclosure | Config checks now; enforcement Phase 2 onward |
| Secrets in artifacts/logs | No raw keys in config, bounded/redacted logs, credential separation, retention/deletion | Planned runtime controls |
| Tests changed to bless a patch | Protect tests, fixtures, contracts and control files; separate review for legitimate test updates | Patch contract now; enforcement Phase 4 |
| Forged or stale results | Trusted fixture manifest, recomputed hashes, exact approval binding, independent evaluator | Reference consistency now; custody Phases 2 and 5 |
| Unauthorized artifact downloads | Authenticate shared installations and authorize each run/artifact/log | Required before any non-local exposure |
| Duplicate/replayed integration actions | Event authentication, deduplication, short-lived least-privilege tokens and idempotent writes | Future Phase 7 integration |

## Worker isolation requirements

No execution on the controller host process. No model key, GitHub writer token or production credential in a candidate worker. Preparation and verification have separate policies. The fixture-only policy must prevent external egress and unintended host access; its exact mechanism and supported platform are selected and tested in Phase 2. An ordinary Docker container is not a claim of hostile-code isolation suitable for public uploads. Treat runtime/host patching as an operational responsibility.

## Privacy and retention

The configuration names a credential environment variable, not its secret value. Model use and source transfer remain disabled in the initial example. Explicit project consent is necessary but cannot bypass operator denial. Redaction and exclusions are not a complete secret detector. Source sent to an external provider remains subject to that provider's actual configuration and terms; this document makes no blanket confidentiality claim.

Run metadata and raw source may have different retention periods. Purging raw source can prevent later full reproduction; report that fact instead of retaining it secretly or claiming indefinite reproducibility. A future hosted installation needs verified deletion, backup retention handling and organization-level controls.

## Release blockers

Unauthorized repository/credential access, uncontrolled host execution, misleading verified results, protected-file mutation and cross-project access block the corresponding external release. Passing schema tests does not close any runtime security threat by itself. Security findings must name the affected boundary, reproduction and remaining risk.
