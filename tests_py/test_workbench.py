"""Local HTTP review workflow, stale approvals, custody, recovery and exports."""
import copy
import http.client
import json
import os
import shutil
import socket
import ipaddress
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from api_migration.jsonio import ContractError,canonical,digest
from api_migration.migration_files import inventory
from api_migration.workbench import Workbench,check_review_export
from api_migration.workbench_store import Journal,Conflict,BUSY
from api_migration.workbench_server import ReviewServer

ORIGINAL_CONNECT=socket.socket.connect
ORIGINAL_CONNECT_EX=socket.socket.connect_ex
ORIGINAL_RESOLVE=socket.getaddrinfo


def loopback_host(host):
    if host=='localhost':return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False


def guarded_connect(sock,address):
    if not isinstance(address,tuple) or not loopback_host(address[0]):
        raise PermissionError('Test harness forbids non-loopback network connections')
    return ORIGINAL_CONNECT(sock,address)


def guarded_connect_ex(sock,address):
    if not isinstance(address,tuple) or not loopback_host(address[0]):
        raise PermissionError('Test harness forbids non-loopback network connections')
    return ORIGINAL_CONNECT_EX(sock,address)


def guarded_resolve(host,*args,**kwargs):
    if not loopback_host(host):raise PermissionError('Test harness forbids external DNS')
    return ORIGINAL_RESOLVE(host,*args,**kwargs)


def setUpModule():
    socket.socket.connect=guarded_connect
    socket.socket.connect_ex=guarded_connect_ex
    socket.getaddrinfo=guarded_resolve


def tearDownModule():
    socket.socket.connect=ORIGINAL_CONNECT
    socket.socket.connect_ex=ORIGINAL_CONNECT_EX
    socket.getaddrinfo=ORIGINAL_RESOLVE


def wait_for(manager,run_id,timeout=30):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        run=manager.store.get(run_id)
        if run['stage'] not in BUSY:return manager.view(run_id)
        time.sleep(0.02)
    raise AssertionError('Bounded workbench action did not finish')


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'journal'

    def test_second_instance_is_rejected(self):
        journal=Journal(self.path)
        try:
            with self.assertRaises(Conflict):Journal(self.path)
        finally:journal.close()
        Journal(self.path).close()

    def test_restart_interrupts_inflight_action(self):
        journal=Journal(self.path);run=journal.create();journal.close()
        restored=Journal(self.path)
        try:
            row=restored.get(run)
            self.assertEqual(row['stage'],'interrupted')
            self.assertEqual(row['events'][-1]['type'],'interrupted')
        finally:restored.close()

    def test_cancel_wins_over_result_commit(self):
        journal=Journal(self.path)
        try:
            run=journal.create();journal.cancel(run,1)
            journal.finish(run,'analyzing','analysis_ready',{'unapproved_result':'must not commit'})
            row=journal.get(run)
            self.assertEqual(row['stage'],'cancelled');self.assertEqual(row['data'],{})
            with self.assertRaises(Conflict):journal.cancel(run,row['revision'])
        finally:journal.close()

    def test_stale_revision_does_not_mutate_stage(self):
        journal=Journal(self.path)
        try:
            run=journal.create();journal.finish(run,'analyzing','analysis_ready')
            with self.assertRaises(Conflict):journal.start(run,1,{'analysis_ready'},'building','stale')
            self.assertEqual(journal.get(run)['stage'],'analysis_ready')
        finally:journal.close()

    def test_only_one_run_can_be_active(self):
        journal=Journal(self.path)
        try:
            journal.create()
            with self.assertRaises(Conflict):journal.create()
        finally:journal.close()


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.repo=self.base/'repo'
        shutil.copytree(ROOT/'examples/request-rename-repo',self.repo)
        self.before=inventory(self.repo)
        self.manager=Workbench(self.repo,self.base/'workspace')
        self.server=ReviewServer(self.manager)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=5);self.manager.close()

    def call(self,path,body=None,headers=None,method=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=30)
        default={'Authorization':'Bearer '+self.server.token,'Origin':self.server.origin}
        if body is not None:default['Content-Type']='application/json'
        if headers:
            for key,value in headers.items():
                if value is None:default.pop(key,None)
                else:default[key]=value
        raw=json.dumps(body).encode() if body is not None else None
        connection.request(method or ('POST' if body is not None else 'GET'),path,body=raw,headers=default)
        response=connection.getresponse();data=response.read();status=response.status;response_headers=dict(response.getheaders());connection.close()
        value=json.loads(data) if response_headers.get('Content-Type','').startswith('application/json') else data
        return status,value,response_headers

    def analyzed(self):
        status,run,_=self.call('/api/runs',{})
        self.assertEqual(status,202)
        result=wait_for(self.manager,run['id'])
        self.assertEqual(result['stage'],'analysis_ready',result)
        return result

    def build(self,run):
        mapping=run['analysis']['mapping_candidates'][0]
        usage=next(u for u in run['analysis']['usages'] if u['kind']=='request_field')
        body={'action':'build','revision':run['revision'],'actor':'Test reviewer','reviewed':True,
              'mapping_id':mapping['id'],'usage_id':usage['id'],'analysis_sha256':run['analysis_sha256']}
        status,_,_=self.call('/api/runs/'+run['id']+'/actions',body)
        self.assertEqual(status,202)
        result=wait_for(self.manager,run['id'])
        self.assertEqual(result['stage'],'candidate_ready',result)
        return result,body

    def test_static_ui_and_security_headers(self):
        status,html,headers=self.call('/')
        self.assertEqual(status,200);self.assertIn(b'Review workbench',html)
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(headers['Cache-Control'],'no-store')
        status,js,_=self.call('/app.js');self.assertEqual(status,200)

    def test_token_required_for_api(self):
        status,_,_=self.call('/api/meta',headers={'Authorization':None})
        self.assertEqual(status,403)

    def test_cross_origin_requests_rejected(self):
        for body in (None,{}):
            status,_,_=self.call('/api/runs',body,{'Origin':'http://127.0.0.1:1'})
            self.assertEqual(status,403)

    def test_foreign_host_rejected(self):
        status,_,_=self.call('/api/meta',headers={'Host':'attacker.example'})
        self.assertEqual(status,403)

    def test_post_requires_origin_and_json(self):
        self.assertEqual(self.call('/api/runs',{},headers={'Origin':None})[0],403)
        self.assertEqual(self.call('/api/runs',{},headers={'Content-Type':'text/plain'})[0],400)

    def test_arbitrary_repository_and_unknown_fields_rejected(self):
        self.assertEqual(self.call('/api/runs',{'repo':'/private'})[0],400)
        self.assertEqual(self.call('/api/runs',{'command':['python','evil.py']})[0],400)

    def test_routes_do_not_allow_paths_or_queries(self):
        self.assertEqual(self.call('/api/meta?token=anything')[0],400)
        self.assertEqual(self.call('/api/files/../../private')[0],404)

    def test_analysis_build_and_export_preserve_input(self):
        run=self.analyzed();candidate,_=self.build(run)
        self.assertIn('customer_display_name',candidate['candidate']['diff'])
        self.assertEqual(candidate['display_outcome'],'NOT_VERIFIED')
        status,data,_=self.call('/api/runs/'+run['id']+'/export')
        self.assertEqual(status,200)
        archive=self.base/'download.zip';archive.write_bytes(data);check_review_export(archive)
        self.assertEqual(inventory(self.repo),self.before)

    def test_review_confirmation_required(self):
        run=self.analyzed();mapping=run['analysis']['mapping_candidates'][0]
        usage=next(u for u in run['analysis']['usages'] if u['kind']=='request_field')
        body={'action':'build','revision':run['revision'],'actor':'Reviewer','mapping_id':mapping['id'],
              'usage_id':usage['id'],'analysis_sha256':run['analysis_sha256']}
        self.assertEqual(self.call('/api/runs/'+run['id']+'/actions',body)[0],400)
        self.assertEqual(self.manager.store.get(run['id'])['stage'],'analysis_ready')

    def test_changed_analysis_hash_rejected(self):
        run=self.analyzed();mapping=run['analysis']['mapping_candidates'][0]
        usage=next(u for u in run['analysis']['usages'] if u['kind']=='request_field')
        body={'action':'build','revision':run['revision'],'actor':'Reviewer','reviewed':True,'mapping_id':mapping['id'],
              'usage_id':usage['id'],'analysis_sha256':'0'*64}
        self.assertEqual(self.call('/api/runs/'+run['id']+'/actions',body)[0],409)

    def test_repository_change_blocks_actions(self):
        run=self.analyzed();path=self.repo/'src/payloads.py';path.write_bytes(path.read_bytes()+b'\n# changed\n')
        status,body,_=self.call('/api/runs/'+run['id']+'/actions',{'action':'verify','revision':run['revision'],'actor':'Reviewer'})
        self.assertEqual(status,409);self.assertIn('repository changed',body['error'])

    def test_stale_double_submission_is_rejected(self):
        run=self.analyzed();_,body=self.build(run)
        self.assertEqual(self.call('/api/runs/'+run['id']+'/actions',body)[0],409)

    def test_candidate_approval_binds_reviewed_context(self):
        run=self.analyzed();candidate,_=self.build(run)
        route='/api/runs/'+run['id']+'/actions'
        body={'action':'approve','revision':candidate['revision'],'actor':'Reviewer','reviewed':True,'context_hash':'0'*64}
        self.assertEqual(self.call(route,body)[0],409)
        body['context_hash']=candidate['candidate']['context_hash']
        self.assertEqual(self.call(route,body)[0],202)
        result=wait_for(self.manager,run['id']);self.assertEqual(result['stage'],'approved')
        self.assertTrue(result['candidate']['approved'])
        self.assertEqual(result['display_outcome'],'NOT_VERIFIED')

    def test_windows_verification_is_disabled_without_host_fallback(self):
        run=self.analyzed();candidate,_=self.build(run)
        self.call('/api/runs/'+run['id']+'/actions',{'action':'approve','revision':candidate['revision'],
            'actor':'Reviewer','reviewed':True,'context_hash':candidate['candidate']['context_hash']})
        result=wait_for(self.manager,run['id'])
        with patch('api_migration.workbench.platform.system',return_value='Windows'):
            self.assertFalse(self.call('/api/meta')[1]['verification_platform_supported'])
            self.assertEqual(self.call('/api/runs/'+run['id']+'/actions',{'action':'verify','revision':result['revision'],'actor':'Reviewer'})[0],409)

    def test_corrupt_artifact_does_not_become_verified(self):
        run=self.analyzed();candidate,_=self.build(run)
        row=self.manager.store.get(run['id'])
        bundle=self.manager.path(run['id'],row['data']['bundle'])
        (bundle/'candidate.patch').write_text('misleading diff')
        result=self.manager.view(run['id'])
        self.assertEqual(result['display_outcome'],'VERIFICATION_INCOMPLETE')
        self.assertTrue(result['artifact_errors'])
        self.assertEqual(self.call('/api/runs/'+run['id']+'/export')[0],409)

    def test_only_registered_artifacts_are_downloadable(self):
        run=self.analyzed();artifact=run['artifacts'][0]
        route='/api/runs/'+run['id']+'/artifacts/'
        self.assertEqual(self.call(route+artifact['id'])[0],200)
        self.assertEqual(self.call(route+'0'*64)[0],400)

    def test_unsupported_repository_surfaces_actionable_failure(self):
        (self.repo/'api-migration.json').write_text('{}')
        status,run,_=self.call('/api/runs',{});self.assertEqual(status,202)
        result=wait_for(self.manager,run['id'])
        self.assertEqual(result['stage'],'failed');self.assertIn('Schema',result['error'])

    def test_export_tampering_is_rejected(self):
        run=self.analyzed();archive=self.manager.export(run['id'])
        altered=self.base/'altered.zip'
        with zipfile.ZipFile(archive) as source,zipfile.ZipFile(altered,'w') as target:
            for name in source.namelist():target.writestr(name,b'changed' if name=='review.json' else source.read(name))
        with self.assertRaises(ContractError):check_review_export(altered)

    def test_original_snapshot_change_blocks_actions(self):
        run=self.analyzed();row=self.manager.store.get(run['id'])
        path=self.manager.path(run['id'],row['data']['source'])/'src/client.py'
        path.write_bytes(path.read_bytes()+b'\n# unexpected snapshot change\n')
        status,body,_=self.call('/api/runs/'+run['id']+'/actions',{'action':'verify','revision':run['revision'],'actor':'Reviewer'})
        self.assertEqual(status,409);self.assertIn('stored original snapshot changed',body['error'])

    def test_cancelled_approval_does_not_publish_approval_file(self):
        run=self.analyzed();candidate,_=self.build(run)
        row=self.manager.store.get(run['id']);old_bundle=row['data']['bundle']
        from api_migration.candidates import approve_candidate as original
        entered,release=threading.Event(),threading.Event()
        def slow_approval(*args,**kwargs):
            entered.set()
            if not release.wait(10):raise RuntimeError('Test approval gate expired')
            return original(*args,**kwargs)
        with patch('api_migration.workbench.approve_candidate',side_effect=slow_approval):
            try:
                status,_,_=self.call('/api/runs/'+run['id']+'/actions',{'action':'approve',
                    'revision':candidate['revision'],'actor':'Reviewer','reviewed':True,
                    'context_hash':candidate['candidate']['context_hash']})
                self.assertEqual(status,202);self.assertTrue(entered.wait(10))
                current=self.manager.store.get(run['id'])
                self.assertEqual(self.call('/api/runs/'+run['id']+'/actions',{'action':'cancel','revision':current['revision']})[0],202)
            finally:release.set()
            result=wait_for(self.manager,run['id'])
        self.assertEqual(result['stage'],'cancelled')
        self.assertEqual(self.manager.store.get(run['id'])['data']['bundle'],old_bundle)
        self.assertFalse(result['candidate']['approved'])

    def test_completed_review_survives_restart_without_reapproval(self):
        run=self.analyzed();candidate,_=self.build(run)
        self.stop()
        restored=Workbench(self.repo,self.base/'workspace')
        try:
            result=restored.view(run['id'])
            self.assertEqual(result['stage'],'candidate_ready')
            self.assertFalse(result['candidate']['approved'])
            self.assertEqual(result['display_outcome'],'NOT_VERIFIED')
        finally:restored.close()


if __name__=='__main__':unittest.main(verbosity=2)
