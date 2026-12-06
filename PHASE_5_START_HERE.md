# Phase 5 source release

Phases 4 and 5 are implemented and qualified for the registered `request-rename-v1` example. Read `docs/PHASE_4_5_WALKTHROUGH.md` for what changed and why. The current code is deterministic and does not use a model provider.

## Windows development

Open the extracted `api-migration-agent` directory and run:

```powershell
py -3.12 setup_and_test.py
.\.venv-approvals\Scripts\python.exe -I -B tools/demo_request_rename.py --output ..\rename-demo --approve-fixture
```

Setup uses the bundled hash-locked controller dependencies. The demonstration creates an analyzed, reviewed first-party candidate and displays its diff. It does not execute consumer code on Windows. Output directories must be new. To request behavioral verification, add `--verify` only on qualified Linux; Windows correctly reports VERIFICATION_INCOMPLETE.

## Linux qualification

Provide Python 3.12, pip, bubblewrap, util-linux unshare and Node 22+. Create the controller environment with `python3.12 setup_and_test.py`. On a Linux host where doctor passes directly:

```bash
PYTHONPATH=src .venv-approvals/bin/python -m api_migration doctor
.venv-approvals/bin/python tools/qualify_linux.py
.venv-approvals/bin/python tools/demo_request_rename.py --output ../verified-demo --approve-fixture --verify
```

The provisioned Vercel VM requires an outer private proc mount. Its tested interpreter is `/vercel/controller-env/bin/python`:

```bash
sh tools/vercel_private_proc.sh /vercel/controller-env/bin/python tools/demo_request_rename.py --output ../verified-demo --approve-fixture --verify
```

For UV environments, ensure the interpreter symlink resolves directly to the versioned installation mounted by the sandbox. The wrapper requires sudo and changes only its new outer mount/PID namespace. Do not replace a failed doctor with unrestricted host execution.

## Engineer workflow commands

The new CLI commands are `candidate-build --repo REPO --analysis REPORT --approval MAPPING_APPROVAL --output NEW_BUNDLE`, `candidate-inspect BUNDLE`, `candidate-approve BUNDLE --actor REVIEWER`, `candidate-verify BUNDLE --output NEW_VERIFICATION`, and `migration-export-check VERIFICATION_DIRECTORY`. Run them after `python -m api_migration` with `PYTHONPATH=src`. Candidate approval follows review of the actual diff; mapping approval alone does not approve candidate bytes. The verifier also supports `--cancel-file PATH`.

An engineer's mapping approval is JSON with `analysis_sha256`, `mapping_id` and `usage_id`, taken from the actual reviewed report. Use the first-party demo to see a concrete example; do not copy its IDs into another repository.

The source release includes current qualification logs and selected actual run evidence. Delivery notes identify any omitted redundant prepared runtime tree. Original/candidate source copies and offline wheels are included for reproduction. Hash manifests establish integrity, not authenticity against an operator who can replace all artifacts.
