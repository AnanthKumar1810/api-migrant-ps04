# Migration Studio operator guide

[Project overview](../README.md) · [Guided demo](docs/DEMO.md) · [Examples](examples/README.md) · [Explorer](EXPLORER.md) · [Test results](docs/BENCHMARKS.md)

Use this guide for the local browser app. Start with the invoice case to review a patch, or use the billing case below for a full isolated comparison. See [workspace and model notes](REVIEW-NOTES.md) for additional checks.

## Run

From this directory with Python 3.12 or later, run

```bash
python server.py --open --port 0
```

Open the printed loopback address if the browser does not launch. For a disposable history, add `--state-dir` followed by a fresh private directory outside your checkout. Packaged Windows builds include Python and start with `Start.cmd`. The 1.6 release archives predate Codebase Explorer.

## Optional model review

[Set up Adaption or a local checkpoint](docs/ADAPTION.md) to request advice on a single finding. Model suggestions require a separate confirmation before any change can be prepared.

## Before running custom tests

Analysis, patch review, JSON-only examples and registered demos do not require Linux. **Custom execution requires Linux x86-64 or WSL2 Ubuntu on Windows.** Windows users without Ubuntu can first run `wsl --install -d Ubuntu` and complete setup. In Ubuntu, run `sudo apt update` and `sudo apt install python3 bubblewrap util-linux`.

Select **Check Linux isolation** in Review. If the environment blocks Bubblewrap from opening a `NETLINK_ROUTE` socket for loopback setup, the worker uses `/usr/bin/unshare` from util-linux to create a private network namespace with loopback down. Bubblewrap still isolates the application. If qualification still fails, custom execution stays blocked and your patch remains available for review.

## Complete custom migration walkthrough

1. Choose **Try a guided example → Custom project checks**, then **Analyze changes**. This is a synthetic custom billing application, distinct from the registered sample; you can replace it with your Python files and contracts.
2. Explicitly map `/total` to `/billing/amount_cents`, select integer minor units divided by 100, describe the legacy float contract, confirm and save.
3. Prepare the response patch and inspect the exact diff and unchanged downstream service.
4. Review the separately loaded `test_billing.py` plan. With your own project, upload `test_*.py` files or paste the plan JSON. Confirm and **Save reviewed test plan**.
5. Press **Check Linux isolation** and review all 23 boundary checks. Select **Approve exact patch** to approve the patch together with the saved test plan.
6. Confirm custom execution and press **Run isolated checks**. Each run requalifies the boundary; the original and candidate run in separate fresh environments. The included example produces original **0/3**, candidate **3/3**, restoring numeric values, float type and downstream formatted output against independently supplied new API responses.
7. Inspect logs, qualification and scope. Download the patch, review JSON and activity trace in **Export**. Source repositories are never overwritten.

## Supported custom test mode

- Python `unittest`, 1–20 distinct top-level `test_*.py` files, total 128 KB. Tests are a separate protected snapshot; the model cannot edit them.
- Standard library and bundled HTTPX only. Mock external APIs with `unittest.mock` or HTTPX MockTransport. No network sockets, subprocesses, threads, dependency installation, arbitrary commands, pytest plugins, databases or live services.
- Read-only application, tests, harness and dependencies; private process/user/network/mount namespaces; UID/GID 65534; no capabilities; cleared environment; irreversible x86-64 seccomp filter before custom imports. Host homes, Windows drives, service sockets and credentials are not mounted.
- 384 MB address space, 5 CPU seconds, operator-selected 2–20 second wall timeout per comparison, 32 MB temporary filesystem, 8 MB per-file writes and bounded output. These are per-process limits, not cgroup aggregate accounting. Creating additional processes/threads is denied.
- Empty suites, skips/expected failures, import errors, timeouts and output overflow cannot pass. Candidate results must cover the exact approved patch, semantic mapping and saved test plan. Test edits clear approval and results; stale decisions fail.
- A passing original and candidate reports that a regression was **not demonstrated**. Coverage depends on operator-supplied assertions. Tests and application share a Python process: this is **not a tamper-proof oracle against malicious test evasion**. Linux kernel/WSL, Python, bubblewrap, trusted harness and bundled dependencies remain trusted. Keep the host patched; this local single-operator workflow is not a public multi-tenant execution service.

## Verification evidence

`python tests_isolation.py` requires real qualified Linux isolation. See the [benchmark guide](docs/BENCHMARKS.md) for focused checks and full discovery. See [QUALIFICATION.html](QUALIFICATION.html), [ISOLATED_VERIFICATION.html](ISOLATED_VERIFICATION.html), and `evidence/v1-5-*`. Live optional model providers are not part of these deterministic checks.

The earlier registered HTTP fixture demos and data-only response mapping checks remain available and keep distinct verdicts. Older 1.3 semantic-mapping and architecture documents describe historical scope; the current custom execution path is documented here.

Custom checks must observe execution in every changed application file. The development version also requires reaching each declared call line. Neither check establishes branch coverage. Unrelated passing tests cannot verify the candidate.

## Shared payload helper walkthrough (1.5)

Choose **Shared payload helper** under **Try a guided example**, analyze, select and confirm the customer_name → customer_display_name mapping, then prepare the patch. Inspect the call-site expansion in client.py: payloads.py and its unrelated callers are unchanged. Save the separately loaded test plan (the existing test plus three new behavior assertions), check Linux isolation, approve the exact patch/plan and separately run custom isolated checks. Expected comparison: original 1/4, candidate 4/4. The preserved original helper test passes in both; new tests assert the new API key, preserved values/response, and unchanged shared helper/metadata behavior.

This fixture comes from existing examples/request-rename-repo and is synthetic. No customer-repository coverage is claimed. See [authoritative architecture](ARCHITECTURE.md), [security](SECURITY.md) and [support matrix](SUPPORT.md). Historical phase docs describe the separate CLI or earlier app releases.

## Product interface (1.6)

The starting page is organized into Project details, API contracts and Application source. Select your files or expand the contract/source editors to paste content; the action bar shows what is still missing. Examples are optional under Try a guided example. Continue through Changes → Review → Verification → Export; locked steps cannot be skipped before their required saved state exists.

The sidebar includes saved-migration search. The Workspace guide opens without leaving your task. Maintained tests appear as individually reviewable files; raw test-plan JSON, timeout and identities are under advanced disclosures. Verification modes remain clearly separated and every execution still requires fresh consent. Export provides patch, review JSON and activity downloads.

Recorded 1.6 qualification: 12 DOM interaction scenarios using real HTTP/WSL, plus 47 relevant backend regression tests. Browser visual inspection, native file-picker dialogs and screen-reader behavior were outside that recorded run. See [the interface report](QUALIFICATION.html) and [development UI checks](ui-tests/README.md).
