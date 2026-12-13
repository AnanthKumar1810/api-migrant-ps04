# Reproduce the migration benchmark

[Project overview](../../README.md#results) · [Case definitions](../benchmarks/architecture_cases.py) · [Scoring code](../benchmark_architecture.py) · [Archived output](../evidence/architecture-benchmark.json)

Run from `migration-studio/` with Python 3.12 or newer. The comparison uses the bundled baseline archive and does not require a model key.

```bash
python benchmark_architecture.py --output benchmark-local.json
python -m unittest tests_engine tests_explorer tests_benchmark
```

Open `benchmark-local.json` and compare each entry under `strategies`. Inspect the individual cases as well as the summaries. Component hashes and Python versions can differ from the archived run.

| Metric | Interpretation |
| --- | --- |
| auto_exact_matches | For the eight supported cases, the proposed files match the expected files exactly. Equivalent formatting can still count as a mismatch. |
| manual_safe_no_edit | For ten review cases, the source remains unchanged. Check manual_review_signaled separately to exclude silent inaction. |
| cases_with_unrelated_edits | Number of cases with edits outside the allowed source intervals. One case may contain multiple segments. |
| error_cases | Failures during evaluation. Inspect these before interpreting the other totals. |

The text strategy receives hints about what to replace. The archived 1.1 engine provides a historical comparison. Neither is an external model evaluation. Cases are authored regression examples, not a random sample of customer repositories.

## Other evidence

- [Invoice comparison](../evidence/v1-6-shared-helper-review.json) reports the actual isolated fixture outcome. The benchmark above only scores patch decisions.
- [1.6 test record](../evidence/v1-6-tests-summary.json) covers 47 targeted backend tests. [Interface record](../evidence/v1-6-ui-checks.json) documents the separate UI scenarios. These counts belong to that release.
- For full local discovery run `python -m unittest discover -v`. The isolated suites require a qualified environment. A failed qualification must be reported as such.
- For real browser interactions follow the [explorer test instructions](../EXPLORER.md#development-checks). The [DOM suite](../ui-tests/README.md) has its own prerequisites.

When reporting a new run, record the commit, Python version, operating system, command and failures. Avoid mixing package indexing totals, example counts and executed tests into a single success rate.
