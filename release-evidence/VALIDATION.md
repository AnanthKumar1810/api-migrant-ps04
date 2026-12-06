# Release 0.8.0: actual qualification and remaining evidence

The remaining local software is implemented and Linux-qualified. Phase 7 is complete within the local single-user profile. Phase 8's automated reliability gates pass; its real-engineer pilot remains NOT_STARTED. Native Windows HTTP/browser qualification remains pending. This is not a claim of universal API repair or shared hosted production readiness.

| Gate | Actual result |
| --- | --- |
| Existing Python engine suites | 129 passed |
| Phase 6 journal/HTTP and actual Linux workflow | 27 passed |
| New operational/privacy/archive/pilot-contract tests | 37 passed |
| New adversarial HTTP tests | 7 passed |
| Actual Linux security/integration/recovery tests | 15 passed |
| Total Python | **215 passed** |
| Node reference tests | 37 passed |
| Schema cases | 20 passed |
| Real Chromium desktop/mobile workflow | 11 checks passed |
| First-party support-decision corpus | 12/12 expected decisions |
| Repeated actual Linux verification | 3/3 VERIFIED_PATCH, original preserved |
| Context reproducibility | matched across all repeats |
| Actual cancellation | CANCELLED |
| Fresh wheel installation, isolated imports and semantic gate | passed |

The synthetic support corpus contains six supported and six blocked cases. Its observed acceptance precision and supported-case recall are both 1.0 **within these twelve cases only**. Median full-run elapsed time was 6850 ms and nearest-rank p95 was 7400 ms over just three repeats on the temporary host. These are raw small-sample measurements, not production SLOs or representative real-world accuracy.

The actual repeated behavior matrix was original/old 4/4 passing, original/new 0/4 passing, candidate/new 4/4 passing. Unit tests passed in all three combinations, illustrating the integration regression they missed. The independent registered behavior comparison, complete identities and explicit candidate approval were required for VERIFIED_PATCH.

Qualification exercised stale/altered evidence, trusted-receipt mismatch, real Git patch application in a disposable checkout, backup and restore of actual verified history, abrupt subprocess exit and interrupted recovery, CRLF diff identity, bounded HTTP requests/connections, portable archive names and pre-copy credential guard failures. Keys and synthetic pilot observations were temporary test data and are not delivered as human results.

The fresh wheel installation ran outside the source checkout with isolated imports, confirmed static UI assets and the final permission/privacy changes, and validated a real exported review. No public application port or persistent hosting was enabled. The temporary test environment is stopped after evidence collection.

The previous managed Windows runtime HTTP route was rejected by automatic approval review over an unexpected external telemetry connection with an unknown payload. It was not bypassed. All runtime qualification reported here is actual Linux; local Python syntax checks do not close native Windows UI qualification.

Current evidence: accepted/ contains the successful final qualifier's complete logs and reliability records. browser-report.json, browser-gate.json and installed-smoke.json record current browser/export and fresh-install results. Prior Phase 5/6 evidence remains historical. The full downloaded browser export is not embedded redundantly; browser-gate.json records its successful validation and digest. Reproduce a full archive with the included fixture, offline wheels and workbench.
