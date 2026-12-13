# Migration Studio 1.6 — current security boundary

Read alongside [the shipped architecture](ARCHITECTURE.md). This describes the local browser app, not the earlier root CLI design.

| Boundary | Implemented control | Remaining limit |
| --- | --- | --- |
| Local HTTP | 127.0.0.1 bind, exact Host and Origin checks, CSRF token, bounded JSON and duplicate-key rejection | No authenticated multi-user identity; do not expose this server publicly |
| Source analysis | Bounded snapshot, strict relative paths, parse-only AST; protected test paths | Static subset cannot establish arbitrary dynamic Python behavior |
| Shared helper | Exact supplied definition, pure dict and binding checks; expand only selected call site | Computed helpers, escaping functions, dynamic mutation and general clients need manual review |
| Generated candidate | Independent exact-span reconstruction, protected tests, signatures and compile-only validation | Passing static checks is not behavioral verification |
| Optional mapping advice | Explicit per-finding consent, allowlisted metadata, no redirects, schema and source validation, no automatic save or approval | Field names and JSON paths can be sensitive. Use only a trusted local checkpoint server. |
| Optional model | Separate consent; selected provider receives code/context; bounded attempts, exact expected-source comparison | Provider is external; do not include secrets in supplied context |
| Custom execution | Fresh actual qualification; bubblewrap + namespaces + seccomp + limits before imports; no host fallback | Kernel and trusted runtime remain trusted; not public multi-tenant isolation |
| Test verdict | Same separate maintained tests; nonempty complete pass, changed-file and declared call-line observation, bound approval | Assertions may be weak; tests and application share a process; malicious oracle evasion is not prevented |
| State and audit | OS ownership lock, atomic replace, revisions, hashes and event chain | Local files contain source; hashes are not authenticated signatures or tamper-proof storage |
| Handoff | Exports candidate diff, source/contracts, decisions and exact verification scope | Exports can contain private project data; no automatic repository merge, commit or deployment |

Do not weaken namespace/OS protections to get a green result. If qualification fails, resolve supported setup or export an unverified patch for separate review. No custom shell commands, dependency installation, network sockets, subprocesses or threads are accepted inside custom verification. External API behavior must be supplied through reviewed offline mocks.

Changing maintained tests revokes approval/results. Test expectations must be independently reviewed rather than weakened to bless a patch. A passing result means only the supplied checks passed within their declared scope. Maintain normal code review, broader application tests and release controls.

## Development extension

See [Codebase Explorer](EXPLORER.md) for the optional static graph, advisory evidence and consent-based loopback summary service.
