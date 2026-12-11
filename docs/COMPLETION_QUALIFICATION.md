# Release completion qualification

Status: Windows harness implemented and syntax parsed; native Windows execution NOT RUN. Human pilot NOT_STARTED. Existing Linux results are historical. Do not mark either gate passed until actual evidence exists.

## Windows x64

Use a trusted local checkout, Python 3.12 and a pre-provisioned Node/Playwright Chromium installation. Do not bypass the prior runtime telemetry concern: enforce host-level outbound network restrictions during qualification (page routing alone is not process-wide isolation). Do not enable consumer execution on Windows.

```powershell
py -3.12 setup_and_test.py
if ($LASTEXITCODE -ne 0) { throw 'Setup failed' }
$env:CONTROLLER_PYTHON = (Resolve-Path .venv-approvals/Scripts/python.exe).Path
& $env:CONTROLLER_PYTHON -B tests_py/test_workbench.py
if ($LASTEXITCODE -ne 0) { throw 'HTTP review failed' }
& $env:CONTROLLER_PYTHON -B tests_py/test_security_http.py
if ($LASTEXITCODE -ne 0) { throw 'HTTP security failed' }
$env:REVIEW_TEST_WORKSPACE = Join-Path $env:TEMP ('migration-review-' + [guid]::NewGuid())
node --check tests_browser/check_windows_review.cjs
if ($LASTEXITCODE -ne 0) { throw 'Syntax check failed' }
node tests_browser/check_windows_review.cjs
if ($LASTEXITCODE -ne 0) { throw 'Browser qualification failed' }
```

Preserve stdout/stderr, browser-report.json, screenshots and export privately. Record host/runtime versions and outbound network monitoring evidence separately. The Windows result must remain NOT_VERIFIED for the approved candidate. Repeat the existing Linux qualification independently on a qualified Linux host; no host execution fallback.

## Human pilot

Follow PILOT_PROTOCOL.md with three to five consenting engineers, recording actual independent attempts, including failures, and addressing confirmed defects. No synthetic results count. Record observations with the existing pilot-record command and aggregate with pilot-report. Completion requires reviewing misleading-success risks and usability failures, then rerunning affected gates after fixes.

No public deployment, merge to main, or broader migration support is claimed by this change.
