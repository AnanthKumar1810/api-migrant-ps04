"""Package checked source, wheel and actual baseline evidence without dev caches."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--output-directory',type=Path,required=True)
args=parser.parse_args()
out=args.output_directory.resolve()
out.mkdir(parents=True,exist_ok=True)
work=root/'release-work'
python_log=(work/'python-tests.txt').read_text()
node_log=(work/'node-tests.txt').read_text()
assert re.search(r'Ran 40 tests',python_log) and python_log.rstrip().endswith('OK')
assert re.search(r'tests 37',node_log) and 'fail 0' in node_log and 'skipped 0' in node_log
contracts=json.loads((work/'contracts.json').read_text())
assert contracts['schema_cases_passed']==20
smoke=json.loads((work/'installed-smoke.json').read_text())
assert smoke['fresh_target_install'] and not smoke['fresh_machine_test']
run=Path(smoke['baseline']['directory'])
bundle=json.loads((run/'evidence-bundle.json').read_text())
assert bundle['report']['outcome']=='NEEDS_REVIEW'
assert [r['status'] for r in bundle['checks']]==['passed','passed','passed','failed']
assert bundle['checks'][-1]['counts']=={'collected':3,'passed':1,'failed':2,'skipped':0}
wheel=root/'dist/api_migration_agent-0.2.0-py3-none-any.whl'
with zipfile.ZipFile(wheel) as z:
    for p in (root/'src/api_migration').rglob('*.py'):
        if '__pycache__' not in p.parts:
            assert z.read(p.relative_to(root/'src').as_posix())==p.read_bytes()

validation='Phase 2 release validation — 5 December 2026\n\n'+python_log+'\n\nPhase 1 reference suite\n'+node_log+'\n\nSchema checks\n'+json.dumps(contracts,indent=2)+'\n\nInstalled wheel smoke (fresh target, same preprovisioned runtime; not a new machine)\n'+json.dumps(smoke,indent=2)+'\n'
(root/'PHASE_2_VALIDATION.txt').write_text(validation)
report=f'''# API Migration Agent — Phase 2 implementation

Release 0.2.0, 5 December 2026. Phase 2 now performs real isolated original-consumer execution. No model or repair operation was performed.

## Actual result

| Comparison | Unit check | Behavioral cases |
| --- | --- | --- |
| Original consumer, old API | Passed 1/1 | Passed 3/3 |
| Original consumer, new API | Passed 1/1 | Passed 1/3; failed 2/3 |

The invoice field/response changes broke valid invoice creation while rejection handling remained correct. Outcome: **NEEDS_REVIEW**. Analysis coverage is intentionally unresolved until Phase 3; there is no candidate patch and no verified repair claim.

## Implemented

Strict JSON/schema configuration, Python reference-policy port, safe byte-exact snapshots, offline hash-locked wheel preparation, separate Linux user/network/mount/PID namespaces, bounded execution, controller-owned expected output comparison, SQLite events/worker lease, cancellation, crash recovery and manifest-verified exports.

## Verification

40 Python tests passed with no skips, including actual execution, isolation, timeout, memory/output limits, live cancellation and killed-controller recovery. The 37 original Node contract tests passed. The Python outcome/reason port matches 29 reference vectors; 20 structural schema scenarios passed. A fresh installed wheel outside the checkout reproduced the baseline, and its doctor also passed from a venv inheriting the preprovisioned controller dependencies. This was not an independent-machine installation test.

Nine active probes confirmed denied source writes, a hidden real host canary, denied fork, denied external-network connection, cleared environment sentinel, read-only root, separate PID/network namespaces and reachable private loopback fixture. They are evidence for this tested profile, not a general security audit.

## Run from the source package

```bash
export PYTHONPATH="$PWD/src"
python3 -m api_migration doctor
python3 -m api_migration baseline --repo examples/invoice-repo --store .runs
```

The expected baseline exits 2 because NEEDS_REVIEW is an intentional outcome. The JSON gives a run ID and directory. Read REPORT.md and evidence-bundle.json there. Use `python3 -m api_migration verify-export DIRECTORY` to check its manifest; use `export RUN_ID --store .runs --output /absolute/path/run.zip` to create a new evidence archive.

## Scope and installation

Qualified here: Linux x86-64, Python 3.12.16, bubblewrap 0.12.0 and util-linux 2.41.5 with the required namespaces permitted. Docker is absent, so the implemented profile is native Linux isolation with runtime fingerprints, not a Docker image. Missing capability causes refusal, never host execution.

The wheel is inside dist/. Controller dependencies must be provisioned separately; constraints-controller.txt records tested versions, not artifact hashes. Repository preparation itself never downloads and uses the included first-party pure wheel with a SHA-256 lock. The example uses stdlib HTTP to qualify execution; requests/httpx analysis remains Phase 3. Only registered invoice/unittest adapters are supported. Untrusted subprocess/thread creation is denied; resource limits are per-process rather than cgroups. Shared/public hostile-code operation is not qualified.

## Package contents

Source, original contracts, examples, wheel, tests, architecture/decision documentation and actual baseline artifacts under phase2-evidence/. PHASE_2_VALIDATION.txt contains the real commands' output. Start at README.md and docs/PHASE_2.md. The source snapshot and prepared dependency included in the evidence are read-only by design.

## Next phase

Phase 3 connects old/new contract differences to application source and reports confirmed, candidate and unresolved usages. Planning/patching and candidate verification remain later phases.
'''
report_path=out/'API_Migration_Phase_2_Report.md'
archive_path=out/'API_Migration_Phase_2.zip'
if report_path.exists() or archive_path.exists():
    raise SystemExit('Refusing to overwrite an existing release artifact')
report_path.write_text(report)
excluded={'__pycache__','.runs','build','dist','release-work','.git','phase2-evidence','.venv','node_modules'}
entries={}
for path in root.rglob('*'):
    rel=path.relative_to(root)
    if any(part in excluded or part.endswith('.egg-info') for part in rel.parts):
        continue
    if path.is_file() and path.suffix!='.pyc':
        assert not path.is_symlink()
        entries['api-migration-agent/'+rel.as_posix()]=path.read_bytes()
entries['api-migration-agent/dist/'+wheel.name]=wheel.read_bytes()
for path in run.rglob('*'):
    if path.is_file():
        assert not path.is_symlink()
        entries['api-migration-agent/phase2-evidence/'+path.relative_to(run).as_posix()]=path.read_bytes()
entries['api-migration-agent/phase2-evidence/installed-smoke.json']=(work/'installed-smoke.json').read_bytes()
# Keep this extra smoke record outside the original run manifest directory.
smoke_bytes=entries.pop('api-migration-agent/phase2-evidence/installed-smoke.json')
entries['api-migration-agent/INSTALLED_SMOKE.json']=smoke_bytes
with zipfile.ZipFile(archive_path,'x',zipfile.ZIP_DEFLATED) as z:
    for name,body in sorted(entries.items()):
        z.writestr(name,body)
with zipfile.ZipFile(archive_path) as z:
    assert set(z.namelist())==set(entries)
    for name,body in entries.items():
        assert z.read(name)==body
receipt={'archive':str(archive_path),'report':str(report_path),'files':len(entries),'bytes':archive_path.stat().st_size,
         'sha256':hashlib.sha256(archive_path.read_bytes()).hexdigest(),'actual_run_id':bundle['run']['id'],
         'python_tests':40,'node_tests':37,'schema_cases':20,'archive_bytes_verified':True}
(work/'release-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
