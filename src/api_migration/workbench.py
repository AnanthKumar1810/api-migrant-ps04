"""Engineer review workflow. Interface actions reuse the Phase 3-5 engine."""
import json
import platform
import re
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from .analysis import analyze, checked_path
from .approvals import MappingApproval
from .candidates import build_candidate, inspect_candidate, approve_candidate, require_candidate_approval
from .contracts import validate
from .jsonio import ContractError, canonical, digest, read_json
from .migration_files import inventory, identity, write_tree, write_json
from .verification import verify_candidate, verify_migration_export, assess_verification
from .workbench_store import Journal, Conflict, BUSY
from .snapshot import safe_relative


class Workbench:
    def __init__(self,repo,workspace):
        self.repo=Path(repo).resolve(strict=True)
        self.root=Path(workspace).absolute()
        if self.root.resolve().is_relative_to(self.repo) or self.repo.is_relative_to(self.root.resolve()):
            raise ContractError('Workbench workspace must be separate from the input repository')
        self.store=Journal(self.root)
        try:
            registration=self.root/'workspace.json'
            expected={'schema_version':'0.8','repository':str(self.repo)}
            if registration.exists() or registration.is_symlink():
                checked_path(self.root,'workspace.json')
                if read_json(registration)!=expected:
                    raise Conflict('Workspace belongs to another registered repository; choose a fresh workspace')
            else:
                write_json(registration,expected)
            (self.root/'runs').mkdir(exist_ok=True)
            (self.root/'exports').mkdir(exist_ok=True)
            checked_path(self.root,'runs')
            checked_path(self.root,'exports')
        except Exception:
            self.store.close()
            raise
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='migration-review')
        self.closed=False

    def path(self,run_id,relative):
        if not re.fullmatch(r'review-[a-f0-9]{32}',run_id):raise ContractError('Invalid run identifier')
        return checked_path(self.root/'runs'/run_id,relative)

    def fresh(self,run):
        if identity(inventory(self.repo))!=run['data']['original_hash']:
            raise Conflict('The registered repository changed after analysis; start a new run')
        if identity(inventory(self.path(run['id'],run['data']['source'])))!=run['data']['original_hash']:
            raise Conflict('The stored original snapshot changed; start a new run')

    def meta(self):
        supported=platform.system()=='Linux' and platform.machine()=='x86_64'
        return {'schema_version':'0.6','repository':str(self.repo),'workspace':str(self.root),
            'verification_platform_supported':supported,
            'verification_note':'Linux detected; isolation doctor runs before execution' if supported else
                'Analysis and candidate review work here. Actual verification requires qualified Linux x86-64.',
            'profile':'One reviewed top-level request-key rename; local single-user review only'}

    def new_run(self):
        run_id=self.store.create()
        (self.root/'runs'/run_id).mkdir()
        self.pool.submit(self._analyze,run_id)
        return self.store.get(run_id)

    def _analyze(self,run_id):
        try:
            root=self.root/'runs'/run_id
            files=inventory(self.repo)
            from .source_privacy import check_source
            check_source(files)
            write_tree(root/'source',files)
            if inventory(self.repo)!=files:raise Conflict('Repository changed while snapshotting')
            analyze(root/'source',root/'analysis')
            self.store.finish(run_id,'analyzing','analysis_ready',{'source':'source','analysis':'analysis',
                'original_hash':identity(files)})
        except Exception as error:
            self.store.finish(run_id,'analyzing','failed',error=self.error(error))

    @staticmethod
    def error(error):
        return type(error).__name__+': '+str(error)[:700]

    def act(self,run_id,action,revision,actor=None,mapping_id=None,usage_id=None,analysis_sha256=None,context_hash=None):
        if action=='cancel':
            self.store.cancel(run_id,revision)
            return self.store.get(run_id)
        if not isinstance(actor,str) or not actor.strip() or len(actor)>100:
            raise ContractError('Enter a local reviewer identifier (1-100 characters)')
        run=self.store.get(run_id)
        self.fresh(run)
        if action=='build':
            raw=self.path(run_id,run['data']['analysis']+'/analysis.json').read_bytes()
            approval=MappingApproval(analysis_sha256,mapping_id,usage_id)
            if digest(raw)!=approval.analysis_sha256:raise Conflict('The reviewed analysis changed; refresh')
            self.store.start(run_id,revision,{'analysis_ready'},'building',
                'Mapping decision by '+actor+'; report '+approval.analysis_sha256)
            self.pool.submit(self._build,run_id,approval,actor)
        elif action=='approve':
            expected=digest(canonical(inspect_candidate(self.path(run_id,run['data']['bundle']))))
            if context_hash!=expected:raise Conflict('The reviewed candidate context changed; refresh')
            self.store.start(run_id,revision,{'candidate_ready'},'building','Candidate review by '+actor)
            self.pool.submit(self._approve,run_id,actor,context_hash)
        elif action=='verify':
            if not self.meta()['verification_platform_supported']:
                raise Conflict('Verification requires qualified Linux; host execution is forbidden')
            self.store.start(run_id,revision,{'approved'},'verifying','Isolated verification requested by '+actor)
            self.pool.submit(self._verify,run_id)
        else:raise ContractError('Unknown review action')
        return self.store.get(run_id)

    def _build(self,run_id,approval,actor):
        try:
            run=self.store.get(run_id);self.fresh(run)
            relative='candidate-'+uuid.uuid4().hex
            target=self.root/'runs'/run_id/relative
            raw=self.path(run_id,run['data']['analysis']+'/analysis.json').read_bytes()
            build_candidate(self.path(run_id,run['data']['source']),raw,approval,target)
            self.fresh(run)
            self.store.finish(run_id,'building','candidate_ready',{'bundle':relative,
                'mapping_actor':actor,'mapping_approval':asdict(approval)})
        except Exception as error:
            self.store.finish(run_id,'building','failed',error=self.error(error))

    def _approve(self,run_id,actor,expected_context):
        try:
            run=self.store.get(run_id);self.fresh(run)
            # Approval is a new committed bundle, never mutation of the prior view.
            relative='approved-'+uuid.uuid4().hex
            bundle=self.root/'runs'/run_id/relative
            write_tree(bundle,inventory(self.path(run_id,run['data']['bundle'])))
            approval=approve_candidate(bundle,actor)
            if approval['context_hash']!=expected_context:raise Conflict('Candidate changed during approval')
            self.fresh(run)
            self.store.finish(run_id,'building','approved',{'bundle':relative,'candidate_actor':actor})
        except Exception as error:
            self.store.finish(run_id,'building','failed',error=self.error(error))

    def _verify(self,run_id):
        try:
            run=self.store.get(run_id);self.fresh(run)
            relative='verification-'+uuid.uuid4().hex
            report=verify_candidate(self.path(run_id,run['data']['bundle']),self.root/'runs'/run_id/relative,
                cancelled=lambda:self.store.get(run_id)['cancelled'])
            self.fresh(run)
            self.store.finish(run_id,'verifying','completed',{'verification':relative})
        except Exception as error:
            self.store.finish(run_id,'verifying','failed',error=self.error(error))

    def view(self,run_id):
        run=self.store.get(run_id)
        result={key:value for key,value in run.items() if key!='data'}
        result.update(analysis=None,candidate=None,verification=None,artifact_errors=[])
        data=run['data']
        for kind in ('analysis','candidate','verification'):
            try:
                if kind=='analysis' and 'analysis' in data:
                    raw=self.path(run_id,data['analysis']+'/analysis.json').read_bytes()
                    from .jsonio import loads
                    if len(raw)>16*1024*1024:raise ContractError('Analysis exceeds the workbench report limit')
                    report=loads(raw.decode('utf-8'))
                    validate(report,'analysis')
                    result[kind]=report
                    result['analysis_sha256']=digest(raw)
                elif kind=='candidate' and 'bundle' in data:
                    bundle=self.path(run_id,data['bundle'])
                    context=inspect_candidate(bundle)
                    if (bundle/'candidate-approval.json').exists():require_candidate_approval(bundle,context)
                    result[kind]={'context':context,'context_hash':digest(canonical(context)),'diff':(bundle/'candidate.patch').read_bytes().decode('utf-8'),
                        'approved':(bundle/'candidate-approval.json').exists()}
                elif kind=='verification' and 'verification' in data:
                    directory=self.path(run_id,data['verification'])
                    verify_migration_export(directory)
                    report=read_json(directory/'verification.json')
                    validate(report,'migration-verification')
                    if assess_verification(report)!=report['outcome'] or report['verified']!=(report['outcome']=='VERIFIED_PATCH'):
                        raise ContractError('Stored verdict contradicts its evidence')
                    result[kind]=report
            except (ContractError,OSError,ValueError,KeyError,TypeError) as error:
                result['artifact_errors'].append(kind+': '+self.error(error))
        if result['artifact_errors']:
            result['display_outcome']='VERIFICATION_INCOMPLETE'
        elif result['verification']:
            result['display_outcome']=result['verification']['outcome']
        else:result['display_outcome']='NOT_VERIFIED'
        result['artifacts']=self.artifacts(run)
        return result

    def artifacts(self,run):
        available=[]
        for field in ('analysis','bundle','verification'):
            if field not in run['data']:continue
            directory=self.path(run['id'],run['data'][field])
            paths=list(directory.glob('*'))
            if field=='verification' and (directory/'logs').is_dir():paths+=list((directory/'logs').glob('*'))
            for path in sorted(paths):
                if not path.is_file() or path.suffix not in {'.json','.md','.patch','.log'}:continue
                relative=path.relative_to(self.root/'runs'/run['id']).as_posix()
                identifier=digest((run['id']+'\0'+relative).encode())
                available.append({'id':identifier,'name':field+'/'+path.relative_to(directory).as_posix(),
                                  'relative':relative,'bytes':path.stat().st_size})
        return available

    def artifact(self,run_id,artifact_id):
        run=self.store.get(run_id)
        matches=[item for item in self.artifacts(run) if item['id']==artifact_id]
        if len(matches)!=1:raise ContractError('Unknown artifact identifier')
        path=self.path(run_id,matches[0]['relative'])
        if path.stat().st_size>16*1024*1024:raise ContractError('Artifact exceeds download limit; export the run')
        return path.name,path.read_bytes()

    def export(self,run_id):
        run=self.store.get(run_id)
        if run['stage'] in BUSY:raise Conflict('Wait for the active action before exporting')
        detail=self.view(run_id)
        if detail['artifact_errors']:raise Conflict('Artifact integrity failed; export is blocked')
        files={'review.json':canonical(detail)+b'\n'}
        for field in ('analysis','bundle','verification'):
            if field in run['data']:
                for name,data in inventory(self.path(run_id,run['data'][field])).items():
                    files[field+'/'+name]=data
        if sum(map(len,files.values()))>256*1024*1024:raise ContractError('Run export exceeds limit')
        files['review-export-manifest.json']=canonical({'schema_version':'0.6',
            'files':[{'path':name,'sha256':digest(data),'bytes':len(data)} for name,data in sorted(files.items())]})+b'\n'
        if self.store.get(run_id)['revision']!=run['revision']:raise Conflict('Run changed during export; retry')
        target=self.root/'exports'/(run_id+'-'+uuid.uuid4().hex+'.zip')
        with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as archive:
            for name,data in sorted(files.items()):archive.writestr(name,data)
        self.store.log_export(run_id)
        return target

    def close(self):
        if self.closed:return
        self.closed=True
        for run in self.store.list():
            if run['stage'] in BUSY:
                try:self.store.cancel(run['id'],run['revision'])
                except Conflict:pass
        self.pool.shutdown(wait=True,cancel_futures=False)
        self.store.close()


def check_review_export(path):
    from .review_archive import read_archive
    files=read_archive(path)
    return {'integrity':'matched','files':len(files),'authenticity':'Local hash manifests do not establish shared-service authenticity'}
