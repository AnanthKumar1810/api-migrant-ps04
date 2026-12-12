# API Migration Agent — Migration Studio 1.5

A local, human-reviewed Python API migration assistant. Compare old/new OpenAPI 3.0 JSON, inspect a bounded patch, approve a maintained test plan, run qualified isolated checks, and export evidence. This is not a general autonomous coding agent.

Version 1.5 adds safe call-site expansion of pure shared payload helpers and a narrow literal-base HTTPX Client profile. Shared helper definitions, other callers and existing tests are preserved. The existing synthetic invoice project now has a complete isolated migration walkthrough.

- [Run guide and shared-helper walkthrough](migration-studio/README.md)
- [Authoritative shipped architecture](migration-studio/ARCHITECTURE.md)
- [Current security boundary](migration-studio/SECURITY.md)
- [Support matrix](migration-studio/SUPPORT.md)
- [Qualification and evidence](migration-studio/QUALIFICATION.html)
- [Windows 1.5 ZIP](downloads/API_Migration_Agent_1_5_Windows.zip) · [Source ZIP](downloads/API_Migration_Agent_1_5_Source.zip)

Extract the Windows ZIP and run Start.cmd. Browser startup, analysis and review require no separate Python installation. Custom execution additionally requires WSL2 Ubuntu (named Ubuntu), Python 3 and bubblewrap; missing qualification fails closed with no host fallback. The app binds only 127.0.0.1.

Source startup: `cd migration-studio`, then `python server.py --open --port 0` (Python 3.12+). Run the maintained suites from the app directory. `tests_isolation.py` and `tests_shared_payloads.py` require real qualified Linux isolation; absence is a failed qualification, not a skipped success. See evidence/v1-5-tests-summary.json for exact counts and runtime.

The separate `src/api_migration/` CLI and numbered phase documents are historical implementations. [Earlier architecture](docs/history/ARCHITECTURE_PRE_1_5.md) and [earlier threat model](docs/history/SECURITY_PRE_1_5.md) are retained for context, not current app claims. Current storage is locked per-run JSON with atomic replacement, not SQLite, a durable queue or hosted worker leases.

Results cover supplied checks and declared fixtures only. Synthetic tests are not generalized migration accuracy, production readiness, live API validation or authenticated audit evidence. Model assistance remains optional and constrained to the deterministic expected patch.
