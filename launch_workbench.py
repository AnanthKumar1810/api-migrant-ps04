"""Launch the local review UI from this checkout without an editable install."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=ROOT / 'examples/request-rename-repo')
    parser.add_argument('--workspace', type=Path, default=ROOT.parent / 'migration-review-workspace')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args()
    if args.port != 0 and not 1024 <= args.port <= 65535:
        parser.error('Use port 0 or a port from 1024 through 65535')
    from api_migration.jsonio import ContractError
    from api_migration.workbench_server import serve
    try:
        import jsonschema
        serve(args.repo, args.workspace, args.port, args.open)
    except ImportError:
        print('Run setup_and_test.py, then launch with .venv-approvals Python.', file=sys.stderr)
        return 2
    except (ContractError, OSError) as error:
        print('Cannot start workbench: ' + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
