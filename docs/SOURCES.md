# Sources and evidence limits

## Phase 2 additions, reviewed 5 December 2026

- [Bubblewrap README](https://github.com/containers/bubblewrap/blob/main/README.md): filesystem/process/network namespace capabilities and the responsibility of the caller's sandbox policy.
- [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/): hash checking and wheel-only preparation.
- [Python subprocess](https://docs.python.org/3.12/library/subprocess.html): process supervision, session boundaries and explicit timeout cleanup.

Actual execution facts in PHASE_2.md come from the recorded local tests, not inferred from these documents. Python is now available in the new Linux workspace. The historical Phase 1 statements below refer to the earlier Windows environment, not the current runtime.

Reviewed 4 December 2026. External documentation supports technical capabilities; architecture, limits and product requirements are our decisions. No benchmark, real migration or third-party implementation has been executed for this phase.

| Source | What it supports |
| --- | --- |
| [JSON Schema Draft 2020-12 release notes](https://json-schema.org/draft/2020-12/release-notes) | Versioned structural contracts and local definitions/references. |
| [Pydantic strict validation](https://docs.pydantic.dev/latest/concepts/strict_mode/) | Runtime model validation can avoid undesired coercion; the actual port remains to implement. |
| [Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/) | Schema interoperability; generated runtime schemas require conformance rather than two independent contracts. |
| [PowerShell Test-Json](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/test-json?view=powershell-7) | Installed JSON Schema checking; PowerShell 7.4+ uses System.Text.Json and JsonSchema.NET. |
| [oasdiff](https://github.com/oasdiff/oasdiff) | Existing contract difference infrastructure behind an adapter. |
| [Docker Engine security](https://docs.docker.com/engine/security/) | Daemon/host access is a sensitive trust boundary; mounting directories or sockets is not harmless. |
| [GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app) | Future integration should request minimum permissions, separately from execution. |

The initial research brief was read from API_Migration_Project_Brief.md. The later eight-phase roadmap and product-quality instruction supersede its sprint limits. The Cehpoint assignment inspired a concrete user problem, explicit scope, deliverables, installation-oriented checks and staged handoff; its phishing-specific metrics and deadlines are not transferred.

The local dependency resolver did not provide a Python runtime, and no Python interpreter is on PATH. A network attempt to inspect a validator package was blocked; no npm dependency was installed. Instead, schema checks use the already installed PowerShell validator. This affects development tooling, not the Python product architecture.
