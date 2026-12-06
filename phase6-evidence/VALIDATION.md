# Phase 6 completion evidence

Qualified on an actual temporary Linux x86-64 VM, Python 3.12.16, kernel 6.18.56; Chromium 159.0.8154.6. No public application port or persistent hosting was enabled. The temporary VM was stopped after evidence collection.

| Layer | Result | Evidence |
| --- | --- | --- |
| Existing Python engine suites | 129 tests passed | regressions/summary.json and named logs |
| New journal and HTTP tests | 26 tests passed | workbench-tests.log |
| Actual HTTP-to-Linux-verifier workflow | 1 test passed | workbench-linux.log |
| Existing Node reference tests | 37 passed | regressions/node-reference.log |
| Schema cases | 20 passed | regressions/schema-cases.log |
| Browser workflow | 11 checks passed | browser-report.json |
| Full downloaded browser ZIP integrity | matched | browser-export-check.json |

Total Python: **156 passed**. Browser checks include both explicit reviews, exact diff, actual verification, downloads, literal untrusted text, no JS errors, no external page requests and mobile layout at 390x844. Desktop was 1440x1000. The initial mobile overflow was fixed before the final successful run.

| Executed comparison | Unit cases | Behavior cases |
| --- | --- | --- |
| Original / old API | 1/1 passed | 4/4 passed |
| Original / new API | 1/1 passed | 0/4 passed |
| Approved candidate / new API | 1/1 passed | 4/4 passed |

The actual displayed result was VERIFIED_PATCH for the declared fixture and cases. Unit tests alone missed the integration break. Candidate/source integrity and the original-preservation assertion passed in the actual HTTP qualification test.

The 26 new tests also cover stale revisions and report/context hashes, source changes, snapshot changes, cancellation during approval, restart recovery, explicit confirmation, origins, Host validation, token requirements, artifact allowlists, corrupt artifacts, export tampering and simulated Windows verification refusal. A simulated platform test is not native Windows qualification.

**Scope:** Phase 6 implementation and Linux qualification are complete for local single-user review of the registered request-key rename profile. Native Windows HTTP/browser qualification and independent user usability testing remain pending. Automatic approval review blocked the Windows managed-runtime HTTP test route over an unexpected external telemetry connection with an unknown payload. That route was stopped; all Phase 6 runtime qualification reported here used isolated Linux. Python syntax was checked locally without restarting the blocked route.

Selected runtime evidence omits redundant prepared trees and copied source. DELIVERY_NOTES.md explains exactly which manifest belongs to the original full export. This selected evidence directory is not itself a complete review-export ZIP.
