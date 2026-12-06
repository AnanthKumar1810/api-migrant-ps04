"""Run all automated release gates on prepared Linux; no skipped execution gates."""
import argparse
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='x86_64':raise RuntimeError('Qualified Linux x86-64 required')
    args.output.mkdir(parents=True,exist_ok=False)
    commands=[('engine',[sys.executable,'tools/qualify_linux.py','--output',str(args.output/'engine')])]
    for name in ['test_workbench.py','test_linux_workbench.py','test_release.py','test_security_http.py','test_linux_release.py']:
        commands.append((name[:-3],[sys.executable,'-B',str(ROOT/'tests_py'/name)]))
    commands.append(('reliability',[sys.executable,'tools/reliability.py','--output',str(args.output/'reliability'),'--repeats','3']))
    env=dict(os.environ,PYTHONPATH=str(ROOT/'src'),PHASE2_PYTHON=sys.executable)
    results=[]
    for name,command in commands:
        observed=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,encoding='utf-8',timeout=300)
        text=observed.stdout+observed.stderr;(args.output/(name+'.log')).write_text(text,encoding='utf-8')
        counts=re.findall(r'Ran (\d+) tests?',text)
        results.append({'name':name,'exit_code':observed.returncode,'tests':int(counts[-1]) if counts else None})
        print(name,observed.returncode,flush=True)
        if observed.returncode:break
    summary={'release':'0.8.0','checks':results,'passed':len(results)==len(commands) and all(r['exit_code']==0 for r in results),
        'human_pilot':'NOT_STARTED','windows_native_ui':'PENDING','hosting':'local_single_user_only'}
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2));return 0 if summary['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
