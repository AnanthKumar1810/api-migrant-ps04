// Authoring helper. The emitted JSON Schemas are the published Phase 1 contracts.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const write = (name, data) => { const target=path.join(root,name); fs.mkdirSync(path.dirname(target),{recursive:true}); fs.writeFileSync(target,JSON.stringify(data,null,2)+'\n'); };
const str=(extra={})=>({type:'string',minLength:1,...extra});
const integer=(min=0,max=Number.MAX_SAFE_INTEGER)=>({type:'integer',minimum:min,maximum:max});
const list=(items,min=0)=>({type:'array',items,minItems:min});
const enumeration=values=>({type:'string',enum:values});
const object=(properties,required=Object.keys(properties))=>({type:'object',properties,required,additionalProperties:false});
const ref=n=>({$ref:'#/$defs/'+n});
const hash=str({pattern:'^[a-f0-9]{64}$'});
const id=str({pattern:'^[a-z][a-z0-9_-]{2,79}$'});
const relative=str({maxLength:240,pattern:'^(?![./\\\\])(?!(?:.*\/)?\\.\\.(?:\/|$))(?!.*[\\\\:])[A-Za-z0-9_.-]+(?:\/[A-Za-z0-9_.-]+)*$'});
const uri=str({pattern:'^https://[^\\s]+$'});
const timestamp=str({pattern:'^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,3})?Z$'});
const schema=(name,body)=>({$schema:'https://json-schema.org/draft/2020-12/schema',$id:'https://api-migration.example/schemas/0.1/'+name, ...body});
const unique=(items,min=1)=>({...list(items,min),uniqueItems:true});
const config=object({
  schema_version:{const:'0.1'}, project:id,
  deployment:object({mode:{const:'local'},bind_host:{const:'127.0.0.1'}}),
  repository:object({root:{const:'.'},source_roots:unique(relative),runtime:enumeration(['python3.12']),http_clients:unique(enumeration(['requests-sync','httpx-sync'])),max_source_files:integer(1,5000),max_source_bytes:integer(1,52428800)}),
  integration:object({id,old_contract:relative,new_contract:relative,openapi_profile:enumeration(['oas30-json-core','oas31-json-core']),migration_notes:{anyOf:[relative,{type:'null'}]}}),
  analysis:object({max_call_depth:integer(1,8),unresolved_policy:{const:'report_and_block_affected_verification'}}),
  repair:object({enabled:{type:'boolean'},editable_roots:unique(relative),protected_roots:unique(relative),approval:{const:'candidate_and_context_hash'},max_candidates:integer(1,5)}),
  preparation:object({profile_id:id,dependency_lock:relative,allow_network:{type:'boolean'},allowed_hosts:unique(str({pattern:'^[a-z0-9.-]+$'}),0),credentials:{const:'none'},timeout_seconds:integer(1,1800)}),
  execution:object({profile_id:id,network:{const:'fixture_only'},credentials:{const:'none'},cpu_limit:integer(1,4),memory_mib:integer(128,8192),pid_limit:integer(16,512),timeout_seconds:integer(1,1800),max_log_bytes:integer(1024,10485760)}),
  verification:object({fixture_id:id,baseline_required:{const:true},checks:unique(object({id,kind:enumeration(['project_tests','behavior']),required:{const:true},command:list(str({maxLength:200}),1),expected_min_cases:integer(1,100000),timeout_seconds:integer(1,1800)}),1)}),
  model:object({enabled:{type:'boolean'},provider_id:id,model_id:str({maxLength:100}),credential_env:str({pattern:'^[A-Z][A-Z0-9_]{2,79}$'}),source_egress:enumeration(['disabled','explicitly_approved']),max_calls:integer(1,50),max_tokens:integer(100,200000)}),
  retention:object({run_days:integer(1,365),raw_source_days:integer(1,30),log_redaction:{const:true}})
});
write('schemas/project.schema.json',schema('project.schema.json',config));
const defs={
  Context:object({source_hash:hash,config_hash:hash,old_contract_hash:hash,new_contract_hash:hash,environment_hash:hash,fixture_hash:hash,guidance_hash:hash,policy_version:{const:'0.1'}}),
  Snapshot:object({id,revision:str(),context:ref('Context'),files:list(object({path:relative,sha256:hash,bytes:integer()}),1)}),
  Run:object({id,created_at:timestamp,updated_at:timestamp,stage:enumeration(['created','validated','baselining','analyzing','awaiting_mapping','proposing','awaiting_approval','verifying','completed']),stop_reason:enumeration(['none','user_cancel','provider_error','unsupported_input']),revision:integer(1),evidence_origin:enumeration(['illustrative','executed']),context:ref('Context'),coverage:enumeration(['complete_for_declared_scope','unresolved_affected_usage','unsupported']),unresolved_mapping_ids:unique(id,0)}),
  Change:object({id,kind:enumeration(['request_property_rename','response_property_relocation','endpoint_path_change','unsupported_change']),operation_id:str(),old_pointer:str(),new_pointer:str(),mapping:enumeration(['proposed','confirmed','not_applicable']),guidance_reference:{anyOf:[str(),{type:'null'}]}}),
  Usage:object({id,change_id:id,path:relative,start_line:integer(1),end_line:integer(1),status:enumeration(['confirmed','candidate','unresolved']),function:str(),evidence:str()}),
  Candidate:object({id,run_id:id,sha256:hash,base_source_hash:hash,context:ref('Context'),changed_files:unique(relative,0),patch_sha256:hash,policy_status:enumeration(['accepted','rejected']),approval_required:{const:true}}),
  Approval:object({candidate_hash:hash,context:ref('Context'),actor_id:id,approved_at:timestamp}),
  Counts:object({collected:integer(),passed:integer(),failed:integer(),skipped:integer()}),
  CheckResult:object({id,check_id:id,run_id:id,phase:enumeration(['old_baseline','new_original','new_candidate']),source_hash:hash,context:ref('Context'),status:enumeration(['passed','failed','skipped','timed_out','infrastructure_error']),counts:ref('Counts'),exit_code:{anyOf:[integer(0,255),{type:'null'}]},duration_ms:integer(),log_sha256:hash,expected_case_ids:unique(id),observed_case_ids:unique(id,0),fixture_ready:{type:'boolean'}}),
  Artifact:object({path:relative,sha256:hash,bytes:integer()}),
  Event:object({sequence:integer(1),run_id:id,at:timestamp,type:enumeration(['run_created','inputs_validated','baseline_completed','analysis_completed','mapping_confirmed','candidate_proposed','candidate_approved','check_completed','cancel_requested','run_completed']),detail:str({maxLength:1000})}),
  Report:object({outcome:enumeration(['VERIFIED_PATCH','NO_CHANGE_OBSERVED','BASELINE_INVALID','NEEDS_REVIEW','UNSUPPORTED','PATCH_FAILED','VERIFICATION_INCOMPLETE','CANCELLED','PROVIDER_ERROR']),verification_scope:str(),limitations:list(str()),reason_codes:unique(str(),1),artifacts:list(ref('Artifact'))}),
  Proposal:object({run_id:id,change_ids:unique(id),summary:str(),edits:list(object({path:relative,original_sha256:hash,old_text:str(),new_text:{type:'string'}}),1)})
};
const bundle=object({schema_version:{const:'0.1'},run:ref('Run'),snapshot:ref('Snapshot'),changes:list(ref('Change')),usages:list(ref('Usage')),candidate:{anyOf:[ref('Candidate'),{type:'null'}]},approval:{anyOf:[ref('Approval'),{type:'null'}]},checks:list(ref('CheckResult')),events:list(ref('Event')),report:ref('Report')});
write('schemas/evidence-bundle.schema.json',schema('evidence-bundle.schema.json',{...bundle,$defs:defs}));
write('schemas/proposal.schema.json',schema('proposal.schema.json',{...defs.Proposal}));
write('schemas/fixture-manifest.schema.json',schema('fixture-manifest.schema.json',object({schema_version:{const:'0.1'},fixture_id:id,fixture_hash:hash,case_sets:unique(object({check_id:id,case_ids:unique(id)}))})));
const project={schema_version:'0.1',project:'invoice-service',deployment:{mode:'local',bind_host:'127.0.0.1'},repository:{root:'.',source_roots:['src'],runtime:'python3.12',http_clients:['requests-sync','httpx-sync'],max_source_files:1000,max_source_bytes:10485760},integration:{id:'invoice-provider',old_contract:'contracts/old.json',new_contract:'contracts/new.json',openapi_profile:'oas30-json-core',migration_notes:'migrations/invoices.md'},analysis:{max_call_depth:3,unresolved_policy:'report_and_block_affected_verification'},repair:{enabled:false,editable_roots:['src/integrations/invoices'],protected_roots:['tests','fixtures','contracts'],approval:'candidate_and_context_hash',max_candidates:3},preparation:{profile_id:'python-locked',dependency_lock:'requirements.lock',allow_network:false,allowed_hosts:[],credentials:'none',timeout_seconds:300},execution:{profile_id:'python-fixture-local',network:'fixture_only',credentials:'none',cpu_limit:1,memory_mib:1024,pid_limit:128,timeout_seconds:300,max_log_bytes:1048576},verification:{fixture_id:'invoice-v1-v2',baseline_required:true,checks:[{id:'existing-tests',kind:'project_tests',required:true,command:['python','-m','pytest','tests/unit'],expected_min_cases:1,timeout_seconds:120},{id:'invoice-behavior',kind:'behavior',required:true,command:['python','-m','pytest','tests/behavior'],expected_min_cases:3,timeout_seconds:120}]},model:{enabled:false,provider_id:'not-configured',model_id:'not-configured',credential_env:'API_MIGRATION_MODEL_KEY',source_egress:'disabled',max_calls:12,max_tokens:40000},retention:{run_days:30,raw_source_days:7,log_redaction:true}};
write('examples/project.json',project);
const context={source_hash:'a'.repeat(64),config_hash:'b'.repeat(64),old_contract_hash:'c'.repeat(64),new_contract_hash:'d'.repeat(64),environment_hash:'e'.repeat(64),fixture_hash:'f'.repeat(64),guidance_hash:'1'.repeat(64),policy_version:'0.1'};
const sample={schema_version:'0.1',run:{id:'run-example',created_at:'2026-12-04T15:00:00Z',updated_at:'2026-12-04T15:00:00Z',stage:'completed',stop_reason:'none',revision:1,evidence_origin:'illustrative',context,coverage:'complete_for_declared_scope',unresolved_mapping_ids:[]},snapshot:{id:'snapshot-example',revision:'illustrative-only',context,files:[{path:'src/integrations/invoices/client.py',sha256:'2'.repeat(64),bytes:100}]},changes:[{id:'change-name',kind:'request_property_rename',operation_id:'createInvoice',old_pointer:'/components/schemas/Invoice/properties/customer_name',new_pointer:'/components/schemas/Invoice/properties/buyer_name',mapping:'confirmed',guidance_reference:'migrations/invoices.md#customer-name'}],usages:[{id:'usage-name',change_id:'change-name',path:'src/integrations/invoices/client.py',start_line:10,end_line:12,status:'confirmed',function:'create_invoice',evidence:'Illustrative source location; source file not implemented.'}],candidate:null,approval:null,checks:[],events:[{sequence:1,run_id:'run-example',at:'2026-12-04T15:00:00Z',type:'run_created',detail:'Illustrative contract example, not an executed migration.'}],report:{outcome:'VERIFICATION_INCOMPLETE',verification_scope:'Illustrative Phase 1 record only; no consumer executed.',limitations:['Execution and behavioral validation are later phases.'],reason_codes:['ILLUSTRATIVE_EVIDENCE'],artifacts:[]}};
write('examples/evidence-bundle.json',sample);
write('examples/proposal.json',{run_id:'run-example',change_ids:['change-name'],summary:'Illustrative rename with explicit guidance; not an executed repair.',edits:[{path:'src/integrations/invoices/client.py',original_sha256:'2'.repeat(64),old_text:'"customer_name": customer_name',new_text:'"buyer_name": customer_name'}]});
write('examples/fixture-manifest.json',{schema_version:'0.1',fixture_id:'invoice-v1-v2',fixture_hash:context.fixture_hash,case_sets:[{check_id:'existing-tests',case_ids:['unit-client']},{check_id:'invoice-behavior',case_ids:['invoice-valid','invoice-other-id','invoice-rejected']}]});
console.log('Wrote 4 schemas and 4 illustrative examples. No runtime implementation was generated.');
