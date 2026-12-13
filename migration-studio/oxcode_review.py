"""Launch one interactive OxCode task on the feature branch, then check its commit."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BRANCH = 'feature/adaption-migration-review'
REVIEW_FILES = {
    'server.py', 'adaption_review.py', 'static/app.js',
    'static/styles.css', 'tests_adaption.py', 'ui-tests/adaption_review_flow.py',
}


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
    paths = git('diff', '--no-renames', '--name-only', previous, 'HEAD').splitlines()
    if not paths or not set(paths) <= {'migration-studio/' + name for name in REVIEW_FILES}:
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
    for key in list(env):
        if key.startswith(('ADAPTION_', 'OPENAI_', 'GEMINI_')) or key in ('GH_TOKEN', 'GITHUB_TOKEN'):
            del env[key]
    if subprocess.run([binary, 'whoami'], cwd=ROOT, env=env, capture_output=True, timeout=30).returncode:
        raise ValueError('OxCode sign-in could not be verified. Run oxcode login and check your free allowance.')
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
