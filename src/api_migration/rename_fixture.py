"""Controller-owned fixture registry and independent behavioral comparison."""
import secrets
from pathlib import Path
from .jsonio import ContractError, canonical, digest, loads

FIXTURE_ID = 'request-rename-v1'
BASE_URL = 'http://127.0.0.1:8765'


def fixture_identity():
    assets = Path(__file__).parent/'runner_assets'
    return digest(canonical({'id':FIXTURE_ID,'base_url':BASE_URL,'version':1})+
        Path(__file__).read_bytes()+b''.join(p.read_bytes() for p in sorted(assets.glob('*.py'))))


def behavior_cases():
    inputs = [('invoice-alice',{'customer':'Alice','amount':1500}),
              ('invoice-bob',{'customer':'Bob','amount':2700}),
              ('invoice-rejected',{'customer':'Alice','amount':-1}),
              ('invoice-fresh',{'customer':'Case-'+secrets.token_hex(5),'amount':7341})]
    return [{'id':key,'input':value,'expected':{'error':'invalid_amount'} if value['amount']<0
             else {'id':'inv_'+value['customer'].lower().replace(' ','_'),'status':'created'}}
            for key,value in inputs]


def compare_observations(raw, cases, api):
    if not isinstance(raw,dict) or set(raw)!={'kind','fixture_ready','cases'} or raw['kind']!='rename_behavior_observation' or raw['fixture_ready'] is not True or not isinstance(raw['cases'],list):
        raise ContractError('Malformed or unready behavioral observation')
    expected = {case['id']:case for case in cases}
    if len(expected)!=len(cases) or len(raw['cases'])!=len(cases):
        raise ContractError('Missing or duplicate behavior cases')
    rows,seen = [],set()
    for row in raw['cases']:
        if not isinstance(row,dict) or set(row)!={'id','returncode','stdout','stderr','requests'} or row['id'] not in expected or row['id'] in seen:
            raise ContractError('Unexpected or duplicate behavior observation')
        seen.add(row['id'])
        case = expected[row['id']]
        key = 'customer_name' if api=='old' else 'customer_display_name'
        payload = {key:case['input']['customer'],'amount':case['input']['amount']}
        expected_status = 422 if case['input']['amount']<0 else 201
        requests = row['requests']
        correct_request = (isinstance(requests,list) and len(requests)==1 and
            requests[0]=={'method':'POST','path':'/invoices','body':payload,'status':expected_status})
        try:
            output = loads(row['stdout'])
        except (ValueError,TypeError):
            output = None
        passed = type(row['returncode']) is int and row['returncode']==0 and output==case['expected'] and correct_request
        reproduced = (api=='new' and isinstance(requests,list) and len(requests)==1 and
            requests[0]=={'method':'POST','path':'/invoices',
                'body':{'customer_name':case['input']['customer'],'amount':case['input']['amount']},
                'status':422} and case['input']['amount']>=0 and type(row['returncode']) is int and row['returncode']==0 and output=={'error':'missing_customer_display_name'})
        rows.append({'id':row['id'],'status':'passed' if passed else 'failed',
                     'rename_regression_observed':reproduced})
    return rows
