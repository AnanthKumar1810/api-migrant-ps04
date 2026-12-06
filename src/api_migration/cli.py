"""Local execution and portable read-only analysis command line. Always refuses an unavailable sandbox."""
import argparse
import os
import json
import re
import sys
import zipfile
from pathlib import Path
from .contracts import load_config
from .jsonio import ContractError
from .snapshot import inventory


def main(argv=None):
    supplied=sys.argv[1:] if argv is None else argv
    if supplied and supplied[0]=='release':
        from .release_cli import main as release_main
        return release_main(supplied[1:])
    parser = argparse.ArgumentParser(description="API migration: read-only impact analysis and isolated Linux baselines")
    commands = parser.add_subparsers(dest="action", required=True)
    p = commands.add_parser("doctor", help="Run actual isolation checks")
    p.add_argument("--config", type=Path)
    p = commands.add_parser('workbench',help='Local engineer review interface')
    p.add_argument('--repo',required=True,type=Path)
    p.add_argument('--workspace',required=True,type=Path)
    p.add_argument('--port',default=0,type=int)
    p.add_argument('--open',action='store_true')
    p = commands.add_parser('review-export-check',help='Validate a workbench evidence ZIP without extracting it')
    p.add_argument('archive',type=Path)
    p = commands.add_parser("baseline", help="Run original integration against old and new fixture APIs")
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--store", default=Path('.runs'), type=Path)
    for name in ('status', 'cancel', 'export'):
        p = commands.add_parser(name)
        p.add_argument('run_id')
        p.add_argument('--store', default=Path('.runs'), type=Path)
        if name == 'export':
            p.add_argument('--output', required=True, type=Path)
    p = commands.add_parser('recover')
    p.add_argument('--store', default=Path('.runs'), type=Path)
    p = commands.add_parser('verify-export')
    p.add_argument('directory', type=Path)
    p = commands.add_parser("analyze", help="Read-only OpenAPI and Python source impact analysis")
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = commands.add_parser('candidate-build', help='Build one deterministic reviewed request-key candidate')
    p.add_argument('--repo',required=True,type=Path)
    p.add_argument('--analysis',required=True,type=Path)
    p.add_argument('--approval',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p = commands.add_parser('candidate-inspect')
    p.add_argument('bundle',type=Path)
    p = commands.add_parser('candidate-approve')
    p.add_argument('bundle',type=Path)
    p.add_argument('--actor',required=True)
    p = commands.add_parser('candidate-verify')
    p.add_argument('bundle',type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--cancel-file',type=Path)
    p = commands.add_parser('migration-export-check')
    p.add_argument('directory',type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action=='workbench':
            from .workbench_server import serve
            if args.port!=0 and not 1024<=args.port<=65535:
                raise ContractError('Use port 0 or an unprivileged port from 1024 to 65535')
            serve(args.repo,args.workspace,args.port,args.open)
            return 0
        if args.action=='review-export-check':
            from .workbench import check_review_export
            print(json.dumps(check_review_export(args.archive),indent=2))
            return 0
        if args.action.startswith('candidate-') or args.action=='migration-export-check':
            from .candidates import build_candidate, inspect_candidate, approve_candidate
            from .approvals import MappingApproval
            from .jsonio import read_json
            if args.action=='candidate-build':
                value = build_candidate(args.repo,args.analysis.read_bytes(),MappingApproval(**read_json(args.approval)),args.output)
            elif args.action=='candidate-inspect':
                value = inspect_candidate(args.bundle)
            elif args.action=='candidate-approve':
                value = approve_candidate(args.bundle,args.actor)
            elif args.action=='candidate-verify':
                from .verification import verify_candidate
                value = verify_candidate(args.bundle,args.output,
                    cancelled=(lambda:args.cancel_file.exists()) if args.cancel_file else None)
            else:
                from .verification import verify_migration_export
                value = verify_migration_export(args.directory)
            print(json.dumps(value,indent=2))
            return 0 if value.get('outcome','VERIFIED_PATCH')=='VERIFIED_PATCH' else 2
        if args.action == "analyze":
            from .analysis import analyze
            value = analyze(args.repo, args.output)
            print(json.dumps(value, indent=2))
            return 2 if value["review_required"] else 0
        if os.name != 'posix':
            raise ContractError('Execution and run-store commands require the supported Linux isolation profile; analyze is portable')
        from .controller import baseline, doctor, verify_export, recover_runs
        from .storage import Store
        code = 0
        if args.action == 'doctor':
            value = doctor(load_config(args.config) if args.config else None)
            code = 0 if value['ready'] else 2
        elif args.action == 'baseline':
            value = baseline(args.repo, args.store)
            code = 130 if value['outcome'] == 'CANCELLED' else 2 if value['outcome'] in ('NEEDS_REVIEW', 'VERIFICATION_INCOMPLETE', 'UNSUPPORTED') else 1 if value['outcome'] in ('PATCH_FAILED', 'BASELINE_INVALID') else 0
        elif args.action == 'verify-export':
            value = verify_export(args.directory)
        else:
            store = Store(args.store)
            try:
                if args.action == 'recover':
                    value = {'recovered_runs': recover_runs(store)}
                else:
                    if not re.fullmatch(r'run-[a-f0-9]{32}', args.run_id):
                        raise ContractError('Invalid run ID')
                    status = store.status(args.run_id)
                    if args.action == 'status':
                        value = status
                    elif args.action == 'cancel':
                        value = {'run_id': args.run_id, 'cancellation_requested': store.cancel(args.run_id)}
                    else:
                        if status['state'] != 'completed':
                            raise ContractError('Run must finish before export')
                        directory = store.root / args.run_id
                        verify_export(directory)
                        if args.output.exists():
                            raise ContractError('Refusing to overwrite an existing export')
                        args.output.parent.mkdir(parents=True, exist_ok=True)
                        with zipfile.ZipFile(args.output, 'x', zipfile.ZIP_DEFLATED) as archive:
                            for name, data in inventory(directory, exclude=False):
                                archive.writestr(args.run_id + '/' + name, data)
                        value = {'run_id': args.run_id, 'archive': str(args.output.absolute())}
            finally:
                store.close()
        print(json.dumps(value, indent=2))
        return code
    except (ContractError, OSError, ValueError) as error:
        print(json.dumps({'error': type(error).__name__, 'detail': str(error)[:1000], 'verified': False}), file=sys.stderr)
        return 2

