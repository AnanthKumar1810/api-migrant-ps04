# Phase 6: local engineering review workbench

The registered request-key rename workflow now has a browser interface, durable review history, explicit review gates, artifact downloads and evidence export. The source version is 0.6.0. This is a local single-user tool; it is not an Internet-facing service.

## Start on Windows

Extract this ZIP into a new directory, open a terminal inside `api-migration-agent`, then run these **terminal commands**:

```powershell
py -3.12 setup_and_test.py
.\.venv-approvals\Scripts\python.exe launch_workbench.py --open
```

The first command installs bundled, hash-locked controller dependencies offline and runs the portable engine suites. The second prints a loopback URL and opens the browser. If it does not open, copy the complete printed URL, including its `#token` fragment, into a browser on the same computer. Keep this URL private. Closing the browser does not stop the server; use Ctrl+C in the terminal.

The default input is `examples/request-rename-repo`. The default review workspace is a sibling of the extracted project, `migration-review-workspace`. Choose a fresh workspace for another repository:

```powershell
.\.venv-approvals\Scripts\python.exe launch_workbench.py --repo C:\path\to\consumer --workspace C:\path\to\review-workspace --open
```

The workspace must be separate from the consumer. Register paths in the terminal; the HTTP API cannot choose arbitrary repositories or commands. No production credentials or model provider are needed. The reviewer label records a local decision; it does not establish an authenticated identity.

## Review in order

1. Enter a reviewer label and click **Analyze repository**. Inspect changes, confirmed source evidence and unresolved coverage. The supplied fixture is one complete top-level request-key rename. Other changes may be reported but block this candidate profile.
2. Review the selected mapping and source location, tick its confirmation, then build a candidate. This approves migration intent for the exact report bytes.
3. Open **Candidate**, inspect the actual diff, tick the separate confirmation and approve that exact candidate. A mapping decision alone cannot authorize verification.
4. Open **Verification** and run the isolated comparison on qualified Linux. Windows supports analysis and candidate review; it does not execute consumer code. An approved candidate still displays NOT_VERIFIED until executed evidence exists.
5. Inspect all six check groups, limitations and logs. Download the evidence ZIP. Restarting the same workspace preserves completed review history; an interrupted action is not silently replayed or marked successful.

## Run actual verification on Linux

On Linux x86-64, provide Python 3.12, pip, bubblewrap and util-linux unshare. Node 22+ is needed for reference regressions, not for the application. Use a fresh environment and ensure the Phase 5 doctor succeeds:

```bash
python3.12 setup_and_test.py
PYTHONPATH=src .venv-approvals/bin/python -m api_migration doctor
.venv-approvals/bin/python launch_workbench.py --open
```

The qualified temporary VM used `sh tools/vercel_private_proc.sh /vercel/controller-env/bin/python launch_workbench.py`. That VM needs a private outer proc mount; this is environment-specific and requires sudo. A failed isolation doctor must be fixed. It never enables an unrestricted host-execution fallback.

Phase 6 tests:

```bash
.venv-approvals/bin/python -B tests_py/test_workbench.py
.venv-approvals/bin/python -B tests_py/test_linux_workbench.py
.venv-approvals/bin/python tools/qualify_linux.py
```

The second test requires actual Linux isolation and never skips it. The browser qualification script is `tests_browser/check_workbench.cjs`; Playwright is an optional developer qualification dependency. See `docs/PHASE_6_WALKTHROUGH.md` for its environment variables and evidence.

Check an exported review archive without extracting it:

```powershell
$env:PYTHONPATH = "$PWD\src"
.\.venv-approvals\Scripts\python.exe -m api_migration review-export-check C:\path\to\review.zip
```

This checks contents against their manifest; it does not authenticate the producer. The CLI verification-directory checker and this workbench ZIP checker accept different formats.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Missing jsonschema | Run setup, then use the project environment's Python, not an unrelated interpreter. |
| Unauthorized or missing token | Reopen the complete URL printed by the running server. Restarting creates a new token. |
| Source/report/context changed | Start a new analysis and review it. Reusing an old decision is rejected. |
| Another workbench owns this workspace | Stop the other server, or choose a different workspace. Do not remove an active lock. |
| Corrupt journal | Preserve it for investigation and choose a fresh workspace. It is not automatically repaired. |
| Interrupted/cancelled/failed action | Read its error and audit history. Start a fresh analysis after fixing the cause. |
| Verification disabled on Windows | Use qualified Linux. Do not interpret candidate approval as a verified result. |
| Doctor not ready | Inspect its isolation probes and fix the Linux host setup before executing. |

Do not put the workspace in a cloud-synchronized/shared folder. Local files are trusted operator state. There is no retention service: stop the server before archiving or removing an entire workspace you no longer need. Hash manifests and actor labels are not protection against a malicious local operator.
