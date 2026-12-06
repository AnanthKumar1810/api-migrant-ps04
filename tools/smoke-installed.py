"""Build/install our trusted release into a fresh target and test outside checkout."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
work=root/'release-work'
work.mkdir(exist_ok=True)
environment={**os.environ,'SOURCE_DATE_EPOCH':'1796428800'}
build=subprocess.run([sys.executable,'-m','pip','wheel',str(root),'--no-build-isolation','--no-deps','--no-index','--wheel-dir',str(root/'dist')],capture_output=True,text=True,env=environment)
(work/'build.txt').write_text(build.stdout+build.stderr)
assert build.returncode==0,build.stderr
wheel=root/'dist/api_migration_agent-0.2.0-py3-none-any.whl'
with tempfile.TemporaryDirectory(prefix='api-migration-installed-') as temp:
    base=Path(temp)
    target=base/'installed'
    installed=subprocess.run([sys.executable,'-m','pip','install','--no-index','--no-deps','--no-compile','--target',str(target),str(wheel)],capture_output=True,text=True)
    assert installed.returncode==0,installed.stderr
    env={**os.environ,'PYTHONPATH':str(target)}
    identity=subprocess.run([sys.executable,'-c','import api_migration,json; print(json.dumps({"file":api_migration.__file__,"version":api_migration.__version__}))'],cwd=base,env=env,capture_output=True,text=True,check=True)
    identity=json.loads(identity.stdout)
    assert Path(identity['file']).is_relative_to(target)
    doctor=subprocess.run([sys.executable,'-m','api_migration','doctor'],cwd=base,env=env,capture_output=True,text=True)
    assert doctor.returncode==0,doctor.stderr+doctor.stdout
    baseline=subprocess.run([sys.executable,'-m','api_migration','baseline','--repo',str(root/'examples/invoice-repo'),'--store',str(work/'installed-runs')],cwd=base,env=env,capture_output=True,text=True)
    assert baseline.returncode==2,baseline.stderr+baseline.stdout
    result=json.loads(baseline.stdout)
    assert result['outcome']=='NEEDS_REVIEW'
    # Also qualify launching from a venv that inherits the preprovisioned controller dependencies.
    subprocess.run([sys.executable,'-m','venv','--without-pip','--system-site-packages',str(base/'venv')],check=True)
    venv=subprocess.run([str(base/'venv/bin/python'),'-m','api_migration','doctor'],cwd=base,env=env,capture_output=True,text=True)
    assert venv.returncode==0,venv.stdout+venv.stderr
    record={'installed_import':identity,'doctor':json.loads(doctor.stdout),'baseline':result,'venv_doctor':json.loads(venv.stdout),'build_from_trusted_source':True,'fresh_target_install':True,'fresh_machine_test':False,'controller_dependencies':'preprovisioned in this Python runtime'}
    (work/'installed-smoke.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'installed_version':identity['version'],'baseline_outcome':result['outcome'],'venv_doctor_ready':True,'run_directory':result['directory']},indent=2))
