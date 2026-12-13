# Consolidated branch checks · 13 December 2026

[Start Studio](../../README.md#run-locally) · [Two example decisions](DEMO.md) · [Benchmark definitions](BENCHMARKS.md)

Use one checkout of `feature/adaption-migration-review`. The application is in `migration-studio/`. No branch switching, account or model key is needed for the local walkthrough.

## What changed

| Branch and reviewed tip | How the work was retained |
| --- | --- |
| main · 68b015c | Base workspace and release history |
| feature/codebase-explorer · dc19d64 | Interactive file map, impact links and isolation fixes already included |
| feature/adaption-migration-review · 92f89f2 | Local metadata preview, consent checks and optional model workflows |
| completion/windows-qualification · 2bb55a1 | Original Windows browser check and qualification procedure for the earlier workbench |
| portfolio/reviewer-experience · adcca5d | Interactive walkthrough updated to use the current invoice and missing-region examples |
| fix/portfolio-dec13 · 7b503a8 | All nine parser cases ported to both contract editors' shared server decoder. The browser still sends original JSON so duplicate keys survive until validation. |

## Results on Linux x86-64

The invoice comparison ran the same four maintained checks against both versions. The original passed **1 of 4** and the candidate passed **4 of 4**. This demonstrates the supplied example. Developers must verify their own contracts and tests separately.

| Check | Observed result |
| --- | --- |
| Studio Python suite | 216 passed |
| Earlier controller Python suite, including Linux isolation | 215 passed |
| Reference contract tests | 37 passed |
| Schema validation | 20 cases passed, 13 documents checked |
| Studio DOM interactions | 12 passed, including approval gates and downloads |
| Chromium walkthrough | Full Studio flow passed at 1440, 820 and 390 pixels. File import, Explorer, preview and the separate reviewer page passed their browser checks. |
| Earlier workbench in Chromium | Verified the approved patch on Linux, downloaded evidence and checked mobile layout |
| Synthetic benchmark | 8 of 8 exact edits, 10 of 10 referred for review without edits, zero unrelated edits in 18 cases |

Python 3.12.16 and Chromium 131 were used. The Adaption SDK check used simulated network responses. No live training or OxCode-authored commit is claimed. The native Windows browser harness passed syntax checking only. See the [Windows procedure](../../docs/COMPLETION_QUALIFICATION.md). These checks cover local execution. Public deployment and event eligibility are separate.

## Repeat the checks

Use a disposable checkout because some tests generate evidence files. For the current app, run the following in `migration-studio/` on a qualified Linux host.

```bash
python -m unittest discover -v
python benchmark_architecture.py --output /tmp/studio-benchmark.json
python server.py --port 0 --state-dir "$(mktemp -d)"
```

Follow the [browser test instructions](../ui-tests/README.md) using the printed loopback URL. Run the [optional advisor checks](ADAPTION.md#reproduce-the-offline-checks) separately.

For the earlier workbench, run these commands at the repository root on Linux with Python 3.12, Node and bubblewrap installed.

```bash
python setup_and_test.py
export PHASE2_PYTHON="$PWD/.venv-approvals/bin/python"
export CONTROLLER_PYTHON="$PHASE2_PYTHON"
PYTHONPATH="$PWD/src" "$PHASE2_PYTHON" -B -m unittest discover -s tests_py -v
npm run verify
```
