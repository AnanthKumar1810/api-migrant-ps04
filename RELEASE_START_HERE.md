# API Migration Agent 0.8.0: local engineering release

Start in the extracted **api-migration-agent** directory. Use a fresh extraction rather than copying files over your older Phase 3 folder. The previous releases and their evidence are retained as history.

## Open the workbench

```powershell
py -3.12 setup_and_test.py
.\.venv-approvals\Scripts\python.exe launch_workbench.py --open
```

This installs bundled controller dependencies offline and runs portable engine/operational tests. It does not qualify Windows isolation or native Windows UI operation. The loopback browser workflow is unchanged: analyze, review mapping, build candidate, inspect the exact diff, approve the candidate, verify on qualified Linux, and download evidence. Original input is preserved. Each review workspace is now bound to its registered repository.

Windows supports analysis and candidate review. Actual consumer execution requires the qualified Linux x86-64 namespace profile. Follow `PHASE_6_START_HERE.md` for Linux prerequisites and `docs/RELEASE_OPERATIONS.md` for operations. No public service, cloud credentials or model provider are required. Closing the browser does not stop the server; use Ctrl+C in its terminal.

## Integrate the evidence into Git and CI

Use the archive downloaded by the workbench. `review-validate` checks the actual bundled candidate, approval, logs and verification, not just a manifest or outcome string. The new commands are under `manage.py release`:

```powershell
$py = ".\.venv-approvals\Scripts\python.exe"
& $py manage.py release review-validate --archive C:\reviews\review.zip
& $py manage.py release seal-keygen --output C:\private-keys\migration-review.key
& $py manage.py release seal --archive C:\reviews\review.zip --key C:\private-keys\migration-review.key --output C:\reviews\review.receipt.json
& $py manage.py release ci-check --archive C:\reviews\review.zip --key C:\private-keys\migration-review.key --receipt C:\reviews\review.receipt.json
& $py manage.py release git-handoff --archive C:\reviews\review.zip --key C:\private-keys\migration-review.key --receipt C:\reviews\review.receipt.json --output C:\reviews\git-handoff.zip
```

The keygen command is run once; all outputs refuse existing files. Keep the key outside source trees, review workspaces, archives and source control. Supply it to CI through your existing secret-file mechanism, using a trusted channel. A matching HMAC identifies possession of that shared key; it is not a digital signature or an authenticated engineer identity. Windows key ACL configuration is an operator responsibility; POSIX group/other-readable keys are rejected.

CI returns exit 0 only after its semantic evidence gate succeeds and the receipt matches. Exit 2 blocks acceptance. An explicit `--allow-unsealed-local` mode exists for the same trusted local operator; do not use that mode for archives from another producer. An old Phase 6 export may need to be regenerated because this release preserves exact CRLF patch bytes in its displayed review record.

The Git handoff contains `migration.patch`, relative-location `impact.sarif`, a context record and a manifest. It creates no commit, branch, merge or pull request. Review it, compare your target with the recorded original, run `git apply --check -p1 migration.patch`, then use your normal review and CI process. The qualification test applies it only in a disposable checkout and confirms exact candidate bytes.

Static SARIF can also be generated without running consumer code:

```powershell
& $py manage.py release sarif --analysis C:\reviews\analysis\analysis.json --output C:\reviews\impact.sarif
```

SARIF omits source snippets, absolute roots, raw notes, logs, actor labels and secrets. It still discloses relative filenames and impacted line numbers. It reports static impact, never a verified migration result. The official SARIF 2.1.0 schema is vendored for offline qualification.

## Back up and restore

Stop the workbench first. Backups include private source and logs; protect them accordingly.

```powershell
& $py manage.py release workspace-backup --workspace C:\reviews\migration-review-workspace --output C:\backups\migration-backup.zip
& $py manage.py release workspace-restore --archive C:\backups\migration-backup.zip --output C:\reviews\restored-workspace
```

Restore only into a new directory, then launch the workbench with the same registered repository and the restored workspace. Incomplete actions become interrupted and are never replayed. Hash checks detect accidental corruption, not a malicious operator replacing both a backup and its manifest. The commands never prune or delete your original workspace.

## Completion status

The local software and automated qualification for Phases 7 and 8 are implemented. Read `docs/PHASE_7_8_WALKTHROUGH.md` for code, choices, tests and limitations, and `release-evidence/` for actual results.

**The real-engineer pilot is not completed.** Its protocol and collector are ready in `docs/PILOT_PROTOCOL.md`. No participants, productivity gains, acceptance rates or human timings have been fabricated. Native Windows HTTP/browser qualification is also pending. This release remains a bounded deterministic migration tool; it is not a universal API repair agent or a public multi-tenant execution service.
