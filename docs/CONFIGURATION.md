# Configuration contract

The authoritative shape is [project.schema.json](../schemas/project.schema.json). The example is [project.json](../examples/project.json). JSON is the first configuration format: it avoids YAML tag/alias behavior and can be validated with existing tools. Safe YAML authoring may be added later with the exact same normalized contract.

## Important settings and their reasons

| Section | Decision | Reason |
| --- | --- | --- |
| `schema_version` | Explicit `0.1`; unknown fields rejected | Typos and incompatible changes cannot silently change behavior. |
| `deployment` | Local and loopback-only | No unauthenticated hosted exposure in the first profile. |
| `repository` | Relative source roots, runtime, clients, file/byte bounds | Predictable analysis scope and resource use. |
| `integration` | Separate old/new contracts and optional guidance | Versions and intended meaning need independent provenance. |
| `repair` | Disabled initially; existing source roots only | No surprise edits before execution and review exist. |
| `preparation` | No network or credentials initially; lockfile required | Environment preparation is code execution, not harmless metadata parsing. |
| `execution` | Fixture-only networking, no credentials, resource limits | Separate test infrastructure from production authority. |
| `verification` | Mandatory old baseline and named required cases | Empty collection or a missing check cannot become success. |
| `model` | Disabled and egress disabled initially | Source sharing requires explicit operator choice. |
| `retention` | 30-day runs, 7-day raw source, redacted logs | Minimize retained sensitive data; actual purge is later implementation. |

Limits are conservative starting values rather than measured service objectives. A deployment operator policy may tighten them. Effective limits are the intersection of operator and project policy; project content cannot loosen the operator boundary. Version 0.1 has no override precedence: a future CLI or environment override affecting behavior must be normalized into the effective configuration and hashed before approval.

## Validation layers

1. Parse strict JSON; runtime parser must reject duplicate keys. Phase 1 examples use unique keys; duplicate-key rejection is a Phase 2 parser requirement.
2. Validate JSON Schema without coercion or inserted defaults. Unknown properties fail.
3. Check cross-field constraints: behavior check present, check IDs unique, editable roots within source scope, no protected overlap, coherent egress and retention.
4. At runtime, validate filesystem ownership, existence, symlinks/junctions, executable policy, fixture registration and environment readiness. A schema-valid path is not an authorized filesystem path.

Relative paths use forward slashes and prohibit drive prefixes, parent traversal and backslashes. Prefix checks compare path components, so `src-safe` is not inside `src`. Phase 1 checks are lexical only; the snapshot service must resolve links safely and resist time-of-check/time-of-use changes.

Commands are nonempty argument arrays. No shell interpolation occurs. The reference policy rejects common shell executable names, including absolute paths. This is not a security filter for arbitrary executables: Python itself can execute arbitrary code. Only reviewed configuration may enter an isolated runner, and its executable allowlist is controlled by the operator.

Model credentials are named by an environment variable, never stored as raw keys in configuration. Enabling the model also requires `source_egress: explicitly_approved`. That flag records configuration intent, not a legal privacy guarantee. It cannot override an operator egress denial.

## Versioning and readiness

Changing source, contracts, fixture, environment, guidance or effective configuration invalidates old approval and verification. Breaking schema changes get a new version with migration instructions. The example references source, contracts and fixtures that do not yet exist: it is structurally valid, **not execution-ready**. A later `doctor` must distinguish those states.
