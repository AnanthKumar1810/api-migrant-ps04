# Migration Studio data handling

## Choose your workspace

**Public Winter demo.** Try the built-in payment example and recorded tournament without supplying any files. Keep confidential files, credentials and production data out of the hosted app.

- The browser downloads the site and its worker from Vercel. For project analysis and ZIP handling, the worker fetches Pyodide 0.27.7 from jsDelivr. Hosting and runtime providers can see normal request metadata such as IP addresses. The runtime runs inside the worker and is part of the trust boundary.
- The app passes selected data to the worker in memory. The hosted analysis path does not post source files or contracts to a project server or LLM. The page's connection restrictions do not establish network isolation for separately loaded worker code. A compromised dependency, extension or site update could change those assumptions.
- Reload to reset the working session. The app has no hosted project history. Browser caches, session restoration, downloaded files and device backups have separate lifetimes. Reloading is not secure erasure.
- Public checks parse supported Python expressions and compile candidates without executing the project. A static pass cannot prove runtime behavior. The tournament shows recorded payload checks. Payment simulation moves no money.

## Local Studio for private projects

1. [Start the Winter version](../README.md#run-locally) on a trusted workstation. Open the printed loopback URL. Do not expose the server via a tunnel or shared proxy. Local processes and browser extensions remain part of your trust boundary.
2. Use a restricted, non-synced directory. Analysis saves JSON run records, including source and contracts, under `migration-studio/.state` by default. Set `--state-dir` to change that location. Treat histories, edits, feedback, test plans and exports as sensitive. The app does not encrypt them at rest or automatically expire them.
3. Keep optional AI disabled for private work. Enabling a provider and consenting to its use can transmit filenames, line numbers, replacement text, surrounding code, finding details, feedback and previous attempts. Small snippets can contain secrets. Review your provider's retention policy first.
4. Static analysis does not require custom execution. Running custom tests is a separate, approved operation requiring qualified Linux isolation. If unavailable, keep the result unverified. Review patches in a separate working copy before applying them.
5. To retire a workspace, stop its server, identify the correct state directory and remove only records you no longer need under your retention policy. Check downloads and backups separately. Closing the browser does not remove saved runs.

These are implementation boundaries, not an independent privacy certification.

## Local controls and limitations

Read alongside [the shipped architecture](ARCHITECTURE.md). This describes the local browser app, not the earlier root CLI design.

| Boundary | Implemented control | Remaining limit |
| --- | --- | --- |
| Local HTTP | 127.0.0.1 bind, exact Host and Origin checks, CSRF token, bounded JSON and duplicate-key rejection | No authenticated multi-user identity; do not expose this server publicly |
| Source analysis | Bounded snapshot, strict relative paths, parse-only AST; protected test paths | Static subset cannot establish arbitrary dynamic Python behavior |
| Shared helper | Exact supplied definition, pure dict and binding checks; expand only selected call site | Computed helpers, escaping functions, dynamic mutation and general clients need manual review |
| Generated candidate | Independent exact-span reconstruction, protected tests, signatures and compile-only validation | Passing static checks is not behavioral verification |
| Optional model | Separate consent; selected provider receives code/context; bounded attempts, exact expected-source comparison | Provider is external; do not include secrets in supplied context |
| Custom execution | Fresh actual qualification; bubblewrap + namespaces + seccomp + limits before imports; no host fallback | Kernel and trusted runtime remain trusted; not public multi-tenant isolation |
| Test verdict | Same separate maintained tests; nonempty complete pass, changed-file and declared call-line observation, bound approval | Assertions may be weak; tests and application share a process; malicious oracle evasion is not prevented |
| State and audit | OS ownership lock, atomic replace, revisions, hashes and event chain | Local files contain source; hashes are not authenticated signatures or tamper-proof storage |
| Handoff | Exports candidate diff, source/contracts, decisions and exact verification scope | Exports can contain private project data; no automatic repository merge, commit or deployment |

Do not weaken namespace/OS protections to get a green result. If qualification fails, resolve supported setup or export an unverified patch for separate review. No custom shell commands, dependency installation, network sockets, subprocesses or threads are accepted inside custom verification. External API behavior must be supplied through reviewed offline mocks.

Changing maintained tests revokes approval/results. Test expectations must be independently reviewed rather than weakened to bless a patch. A passing result means only the supplied checks passed within their declared scope. Maintain normal code review, broader application tests and release controls.

## Development extension

See [Codebase Explorer](EXPLORER.md) for the optional static graph, advisory evidence and consent-based loopback summary service.
