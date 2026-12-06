"""Offline operational/integration commands; no network publication."""
import argparse
import json
import sys
from pathlib import Path
from .jsonio import ContractError, read_json
from .migration_files import write_json


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='action',required=True)
    p=commands.add_parser('sarif');p.add_argument('--analysis',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('review-validate');p.add_argument('--archive',required=True,type=Path)
    p=commands.add_parser('seal-keygen');p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('seal');p.add_argument('--archive',required=True,type=Path);p.add_argument('--key',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    for action in ('ci-check','git-handoff'):
        p=commands.add_parser(action);p.add_argument('--archive',required=True,type=Path)
        p.add_argument('--key',type=Path);p.add_argument('--receipt',type=Path)
        p.add_argument('--allow-unsealed-local',action='store_true')
        if action=='git-handoff':p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('workspace-backup');p.add_argument('--workspace',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('workspace-restore');p.add_argument('--archive',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('pilot-record');p.add_argument('--observation',required=True,type=Path);p.add_argument('--archive',type=Path);p.add_argument('--output',required=True,type=Path)
    p=commands.add_parser('pilot-report');p.add_argument('--records',nargs='*',default=[],type=Path);p.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        from .review_archive import validate_review
        if args.action=='sarif':
            from .integrations import sarif
            value=sarif(args.analysis.read_bytes());write_json(args.output,value)
            value={'written':True,'scope':'Static impact; no verified verdict; relative paths and generic messages only'}
        elif args.action=='review-validate':value=validate_review(args.archive)
        elif args.action=='seal-keygen':
            from .sealing import create_key
            value=create_key(args.output)
        elif args.action=='seal':
            from .sealing import seal
            value=seal(args.archive,args.key,args.output)
        elif args.action in ('ci-check','git-handoff'):
            if args.key is not None and args.receipt is not None:
                from .sealing import verify_seal
                value=verify_seal(args.archive,args.key,args.receipt)
            elif args.allow_unsealed_local and args.key is None and args.receipt is None:
                value=validate_review(args.archive)
            else:raise ContractError('Provide a trusted key and receipt, or explicitly select --allow-unsealed-local')
            if args.action=='git-handoff':
                from .integrations import git_handoff
                value=git_handoff(args.archive,args.output)
        elif args.action=='workspace-backup':
            from .workspace_ops import backup
            value=backup(args.workspace,args.output)
        elif args.action=='workspace-restore':
            from .workspace_ops import restore
            value=restore(args.archive,args.output)
        elif args.action=='pilot-record':
            from .pilot import record
            value=record(read_json(args.observation,max_bytes=16384),args.archive,args.output)
        else:
            from .pilot import aggregate
            value=aggregate(args.records);write_json(args.output,value)
        print(json.dumps(value,indent=2));return 0
    except (ContractError,OSError,ValueError,KeyError,TypeError) as error:
        print(json.dumps({'error':type(error).__name__,'detail':str(error)[:700],'gate':'failed'}),file=sys.stderr)
        return 2
