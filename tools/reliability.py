"""Measured first-party corpus and repeated actual Linux runs, never human pilots."""
import argparse
import json
import math
import platform
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from api_migration.analysis import analyze
from api_migration.approvals import MappingApproval
from api_migration.candidates import build_candidate,approve_candidate,inspect_candidate
from api_migration.jsonio import ContractError,digest
from api_migration.migration_files import inventory,write_json
from api_migration.verification import verify_candidate
from api_migration.pilot import aggregate


def make_candidate(repo,output):
    analyze(repo,output/'analysis')
    raw=(output/'analysis/analysis.json').read_bytes();report=json.loads(raw)
    mapping=next((m for m in report['mapping_candidates'] if m['kind']=='request_field' and not m['ambiguous']),None)
    usage=next((u for u in report['usages'] if u['kind']=='request_field' and u['certainty']=='confirmed'),None)
    if not mapping or not usage:raise ContractError('No supported confirmed request-key mapping')
    bundle=output/'bundle';build_candidate(repo,raw,MappingApproval(digest(raw),mapping['id'],usage['id']),bundle)
    return bundle


def corpus(base):
    rows=[]
    cases=[('ordinary',True),('crlf',True),('single_quotes',True),('unicode_comment',True),('multiline_dict',True),('unrelated_key',True),
           ('expanded_dict',False),('colliding_key',False),('duplicate_key',False),('dynamic_key',False),('same_contract',False),('changed_field_type',False)]
    for name,expected in cases:
        directory=base/name;directory.mkdir();repo=directory/'repo';shutil.copytree(ROOT/'examples/request-rename-repo',repo)
        path=repo/'src/payloads.py';text=path.read_text()
        if name=='crlf':path.write_bytes(text.replace('\n','\r\n').encode())
        elif name=='single_quotes':path.write_text(text.replace('"',"'"))
        elif name=='unicode_comment':path.write_text('# engineering: \u03bb \u20b9\n'+text,encoding='utf-8')
        elif name=='multiline_dict':path.write_text(text.replace('{"customer_name": name, "amount": amount}','{\n        "customer_name": name,\n        "amount": amount,\n    }'))
        elif name=='unrelated_key':path.write_text(text+'\nEXTRA = {"customer_name": "unrelated"}\n')
        elif name=='expanded_dict':path.write_text(text.replace('"amount": amount','**{"amount": amount}'))
        elif name=='colliding_key':path.write_text(text.replace('"amount": amount','"amount": amount, "customer_display_name": name'))
        elif name=='duplicate_key':path.write_text(text.replace('"amount": amount','"amount": amount, "customer_name": name'))
        elif name=='dynamic_key':path.write_text(text.replace('    return {"customer_name": name,','    key = "customer_name"\n    return {key: name,'))
        elif name=='same_contract':(repo/'contracts/new.json').write_bytes((repo/'contracts/old.json').read_bytes())
        elif name=='changed_field_type':
            p=repo/'contracts/new.json';spec=json.loads(p.read_bytes());spec['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['properties']['customer_display_name']['type']='integer';p.write_text(json.dumps(spec))
        before=inventory(repo);started=time.monotonic();reason=None
        try:make_candidate(repo,directory);observed=True
        except ContractError as error:observed=False;reason=str(error)
        preserved=inventory(repo)==before
        rows.append({'id':name,'origin':'first_party_synthetic_case','expected_supported':expected,'candidate_built':observed,
            'passed':observed==expected and preserved,'original_preserved':preserved,'reason':reason,'elapsed_ms':round((time.monotonic()-started)*1000)})
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--repeats',default=3,type=int)
    args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='x86_64':raise RuntimeError('Actual qualified Linux required')
    if not 3<=args.repeats<=20:parser.error('Use 3 through 20 bounded repeats')
    args.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='migration-reliability-') as temporary:
        base=Path(temporary);gold=base/'corpus';gold.mkdir();rows=corpus(gold)
        runs=[]
        for index in range(args.repeats):
            directory=base/('repeat-'+str(index));directory.mkdir();repo=directory/'repo';shutil.copytree(ROOT/'examples/request-rename-repo',repo)
            before=inventory(repo);started=time.monotonic();bundle=make_candidate(repo,directory);approve_candidate(bundle,'automated-reliability-fixture')
            report=verify_candidate(bundle,directory/'verification')
            runs.append({'id':index+1,'outcome':report['outcome'],'verified':report['verified'],
                'context':report['context'],'elapsed_ms':round((time.monotonic()-started)*1000),'original_preserved':inventory(repo)==before,
                'behavior_matrix':{row['phase']:[c['status'] for c in row['cases']] for row in report['checks'] if row['kind']=='behavior'}})
            write_json(args.output/('repeat-'+str(index+1)+'.json'),report)
        # A real cancelled verifier must not issue verified evidence.
        cancelled=verify_candidate(bundle,base/'cancelled-verification',cancelled=lambda:True)
        write_json(args.output/'cancelled-verification.json',cancelled)
    durations=sorted(r['elapsed_ms'] for r in runs)
    tp=sum(r['expected_supported'] and r['candidate_built'] for r in rows)
    fp=sum(not r['expected_supported'] and r['candidate_built'] for r in rows)
    fn=sum(r['expected_supported'] and not r['candidate_built'] for r in rows)
    summary={'schema_version':'0.8','origin':'automated_first_party_qualification','corpus':rows,
        'candidate_acceptance_precision':tp/(tp+fp) if tp+fp else None,'supported_case_recall':tp/(tp+fn) if tp+fn else None,
        'repeated_runs':runs,'context_reproducible':all(r['context']==runs[0]['context'] for r in runs),
        'median_elapsed_ms':statistics.median(durations),'p95_elapsed_ms':durations[math.ceil(.95*len(durations))-1],
        'cancelled_outcome':cancelled['outcome'],'passed':all(r['passed'] for r in rows) and all(r['verified'] and r['outcome']=='VERIFIED_PATCH' and r['original_preserved'] for r in runs) and cancelled['outcome']=='CANCELLED' and all(r['context']==runs[0]['context'] for r in runs),
        'limits':['Small synthetic corpus and one registered API fixture; not representative production reliability.',
            'Three or more repeats do not establish a production latency SLO or universal zero-error rate.',
            'No human participation or engineer productivity improvement is inferred.']}
    write_json(args.output/'reliability.json',summary);write_json(args.output/'pilot-status.json',aggregate([]))
    print(json.dumps({key:value for key,value in summary.items() if key not in ('corpus','repeated_runs')},indent=2))
    return 0 if summary['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
