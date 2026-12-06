Current implementation status: local release 0.8.0; see [the release walkthrough](PHASE_7_8_WALKTHROUGH.md) and [operations](RELEASE_OPERATIONS.md). The original design/status wording below is historical; current qualification is scoped to the registered request-key rename profile. Shared hosted security and real-engineer pilot evidence are not claimed.

# Compatibility and support boundary

**Current implementation:** Phase 2 supplies a Linux x86-64 native execution profile, offline pure-wheel preparation and a registered invoice/unittest fixture. See [PHASE_2.md](PHASE_2.md). The table below remains the initial production target; requests/httpx analysis, repair and other later features are not implemented merely because they appear there.

This is a target support contract, not a list of working runtime features. Today only schemas, examples, reference semantics and their tests exist.

| Capability | Initial production target | Qualification owner |
| --- | --- | --- |
| Consumer runtime | Python 3.12; other minors added only with conformance runs. | Phase 2 |
| HTTP clients | `requests` synchronous and `httpx` synchronous through separate adapters. | Phase 3 |
| Repository | Conventional Python layout, reviewed configuration, locked dependencies and reproducible checks. Initial configured cap: 1,000 source files / 10 MiB. | Phase 2 |
| Deployment | Local CLI; later single-organization self-hosting. | Phases 6–8 |
| Contract formats | JSON first. Safe YAML input is later parser work, not required to use the Phase 1 examples. | Phase 3 |
| OAS 3.0 profile | HTTP JSON operations, primitive/object/array schemas, parameters, required fields, supported nullability, local component references. | Phase 3 |
| OAS 3.1 profile | Same bounded HTTP JSON surface using the correct schema semantics; not a claim of full JSON Schema coverage. | Phase 3 |
| References | Local document references with cycles detected. External file/network references rejected initially. | Phases 2–3 |
| Source analysis | Direct clients, aliases, simple URL construction and bounded local helper/dataflow. Initial max call depth 3. | Phase 3 |
| Repair classes | Confirmed request rename, endpoint replacement and response relocation; combined cases included. | Phases 4–5 |
| Test commands | Reviewed argument arrays executed only inside prepared isolated environments. | Phase 2 |
| Files modified | Existing allowlisted `.py` files only; tests, fixtures, contracts and control files protected. | Phase 4 |

OAS authentication declarations, enum/type changes, pagination, `oneOf`/`anyOf`/`allOf`, complex recursive schemas and dynamic calls must be detected as unsupported or unresolved when encountered outside qualified profiles. The engine must not silently flatten them. It may report them for review; detection is separate from repair support.

Async HTTP, generated SDK internals, other languages, package upgrades, test rewrites, file creation/deletion, production network access and automatic PR merging are excluded initially. A legitimate need to alter tests or dependencies becomes a separately reviewed workflow, never permission for a repair to change its own oracle.

## Expansion rule

To add support, define the exact syntax/semantics, add positive and failure cases, update adapter capability declarations, run an unseen regression corpus, and update documentation. An unresolved dynamic call must not be silently classified as unused. If coverage of an affected path is unresolved, stop verified repair for that integration; unrelated uncertainty must be scoped explicitly rather than hidden.

The runtime must report actual adapter versions and support profile. These configuration values describe intended behavior; they do not turn features on by themselves.
