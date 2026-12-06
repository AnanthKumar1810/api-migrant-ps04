"""First-party fixture demonstration, never automatic approval of user repos."""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from api_migration.analysis import analyze
from api_migration.approvals import MappingApproval
from api_migration.candidates import build_candidate, inspect_candidate, approve_candidate
from api_migration.jsonio import digest, ContractError
from api_migration.migration_files import write_json
from api_migration.verification import verify_candidate


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--approve-fixture',action='store_true',help='Explicitly approve this registered first-party fixture mapping and exact generated candidate')
    parser.add_argument('--verify',action='store_true',help='Requires actual qualified Linux isolation')
    args=parser.parse_args()
    if not args.approve_fixture:
        parser.error('Use --approve-fixture only for this reviewed first-party example')
    output=args.output.absolute()
    output.mkdir(parents=True,exist_ok=False)
    repo=ROOT/'examples/request-rename-repo'
    analyze(repo,output/'analysis')
    raw=(output/'analysis/analysis.json').read_bytes();report=json.loads(raw)
    if len(report['mapping_candidates'])!=1:
        raise ContractError('Fixture must have exactly one mapping')
    mapping=report['mapping_candidates'][0]
    if mapping['old_field']!=['customer_name'] or mapping['new_field']!=['customer_display_name']:
        raise ContractError('Unexpected first-party fixture mapping')
    usages=[u for u in report['usages'] if u['kind']=='request_field' and u['certainty']=='confirmed']
    if len(usages)!=1:
        raise ContractError('Fixture must have exactly one confirmed key location')
    approval=MappingApproval(digest(raw),mapping['id'],usages[0]['id'])
    write_json(output/'mapping-approval.json',asdict(approval))
    build_candidate(repo,raw,approval,output/'bundle')
    context=inspect_candidate(output/'bundle')
    print((output/'bundle/candidate.patch').read_text(),flush=True)
    approve_candidate(output/'bundle','explicit-first-party-fixture-demo')
    print(json.dumps(context,indent=2),flush=True)
    if args.verify:
        observed=verify_candidate(output/'bundle',output/'verification')
        print(json.dumps({'outcome':observed['outcome'],'verified':observed['verified']},indent=2))
        return 0 if observed['verified'] else 2
    print('Candidate created; behavioral verification has not run.')
    return 0


if __name__=='__main__':raise SystemExit(main())
