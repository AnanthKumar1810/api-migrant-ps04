"""Launch one interactive OxCode task on the feature branch, then check its commit."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BRANCH = 'feature/adaption-migration-review'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def preflight():
    if git('branch', '--show-current') != BRANCH:
        raise ValueError(f'Open a checkout of {BRANCH} before continuing.')
    if git('status', '--porcelain'):
        raise ValueError('Use a clean checkout to keep unrelated edits out of the agent commit.')
    return git('rev-parse', 'HEAD')


def check_commit(previous):
    if git('branch', '--show-current') != BRANCH or git('rev-list', '--parents', '-1', 'HEAD').split()[1:] != [previous]:
        raise ValueError('Expected one new commit on the review branch. Inspect git log before continuing.')
    paths = git('diff', '--name-only', previous, 'HEAD').splitlines()
    if not paths or any(not name.startswith('migration-studio/') for name in paths):
        raise ValueError('Unexpected commit scope. Review the changes before publishing.')
    git('diff', '--check', previous, 'HEAD')
    return preflight()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-run', action='store_true', help='Start one authenticated OxCode task.')
    args = parser.parse_args()
    previous = preflight()
    task = ROOT / 'tasks' / 'oxcode-review.md'
    if not args.confirm_run:
        print(task.read_text(encoding='utf-8'))
        print('Preview only. No OxCode run or commit was requested.')
        return
    binary = shutil.which('oxcode')
    if not binary:
        raise ValueError('Install the OxCode CLI and sign in before running this task.')
    env = os.environ.copy()
    for key in ('ADAPTION_API_KEY', 'OPENAI_API_KEY', 'GEMINI_API_KEY', 'ADAPTION_CUSTOM_HEADERS'):
        env.pop(key, None)
    subprocess.run([binary, '--task-file', str(task), '--no-memory', '--no-mcp',
                    '--check-command', 'python -m unittest tests_adaption'], cwd=ROOT, env=env, check=True)
    commit = check_commit(previous)
    subprocess.run([sys.executable, '-m', 'unittest', 'tests_adaption'], cwd=ROOT, check=True)
    subprocess.run(['node', '--check', 'static/app.js'], cwd=ROOT, check=True)
    print('Local commit', commit)
    print('Review the OxCode run and git show before pushing. This script does not push.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
