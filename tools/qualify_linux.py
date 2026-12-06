"""Run actual Linux doctor and every relevant regression suite; no skips."""
import json
import argparse
import os
import platform
import re
import subprocess
import sys
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='x86_64':
        raise RuntimeError('Linux x86-64 is required for qualification')
    from api_migration.controller import doctor
    readiness=doctor()
    output=args.output if args.output is not None else ROOT/'phase5-evidence'/('qualification-'+uuid.uuid4().hex[:12])
    output.mkdir(parents=True,exist_ok=False)
    (output/'doctor.json').write_text(json.dumps(readiness,indent=2)+'\n')
    if not readiness['ready']:
        print(json.dumps(readiness,indent=2))
        return 2
    commands=[('approvals',[sys.executable,'-I','-B','tests_py/test_approvals.py']),
              ('phase3',[sys.executable,'-I','-B','tests_py/test_phase3.py']),
              ('migration',[sys.executable,'-I','-B','tests_py/test_migration.py']),
              ('phase2-linux',[sys.executable,'-B','-m','unittest','discover','-s','tests_py','-p','test_phase2.py','-v']),
              ('phase5-linux',[sys.executable,'-I','-B','tests_py/test_linux_migration.py']),
              ('node-reference',['node','--test','tests/contracts.test.cjs']),
              ('schema-cases',['node','tools/check-contracts.cjs'])]
    env=dict(os.environ,PYTHONPATH=str(ROOT/'src'),PHASE2_PYTHON=sys.executable)
    results=[]
    for name,command in commands:
        observed=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,encoding='utf-8',timeout=240)
        text=observed.stdout+observed.stderr
        (output/(name+'.log')).write_text(text,encoding='utf-8')
        counts=re.findall(r'Ran (\d+) tests?',text)
        node=re.findall(r'tests (\d+)',text)
        results.append({'name':name,'exit_code':observed.returncode,
                        'tests':int(counts[-1]) if counts else int(node[-1]) if node else None})
        print(name,observed.returncode,flush=True)
    summary={'profile':'linux-bwrap-offline-v1','python':platform.python_version(),
             'kernel':platform.release(),'checks':results,'passed':all(r['exit_code']==0 for r in results)}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    return 0 if summary['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
