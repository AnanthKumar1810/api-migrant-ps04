"""Offline controller setup and portable tests: Python 3.12, Windows/Linux x64."""
import os
import platform
import struct
import subprocess
import sys
import venv
from pathlib import Path


def main():
    if sys.version_info[:2]!=(3,12) or platform.system() not in ('Windows','Linux') or struct.calcsize('P')!=8:
        print('Use Python 3.12 on Windows/Linux x64. Linux isolation is qualified separately.')
        return 2
    root=Path(__file__).resolve().parent
    directory=root/'.venv-approvals'
    python=directory/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if directory.is_symlink():
        raise RuntimeError('Refusing a linked environment directory')
    if not directory.exists():
        print('Creating project-local environment...',flush=True)
        venv.EnvBuilder(with_pip=True).create(directory)
    if not python.is_file():
        raise RuntimeError('Incomplete environment: rename .venv-approvals and rerun')
    commands=[
        [str(python),'-I','-B','-m','pip','--isolated','install','--no-index',
         '--find-links',str(root/'wheelhouse'),'--require-hashes','-r',str(root/'approval-requirements.lock')],
        [str(python),'-I','-B','-m','pip','--isolated','check'],
    ]
    commands += [[str(python),'-I','-B',str(root/'tests_py'/name)] for name in
                 ('test_approvals.py','test_phase3.py','test_migration.py','test_release.py')]
    env=dict(os.environ,PHASE2_PYTHON=str(python),PIP_NO_INDEX='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
    for command in commands:
        result=subprocess.run(command,cwd=root,env=env)
        if result.returncode:
            return result.returncode
    print('Portable tests passed. Use tools/qualify_linux.py for actual isolation tests.')
    return 0


if __name__=='__main__':raise SystemExit(main())
