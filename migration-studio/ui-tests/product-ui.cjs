// DOM-level interaction tests against the REAL local API. This is not visual
// browser qualification. Only our trusted app.js executes in this DOM runtime.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');
const base = process.argv[2];
if (!base || !/^http:\/\/127\.0\.0\.1:\d+$/.test(base)) throw new Error('Pass the running app URL: node product-ui.cjs http://127.0.0.1:PORT');
const root = path.resolve(__dirname,'..');
const checks = [];
const requests = [];
const errors = [];
const dom = new JSDOM(fs.readFileSync(path.join(root,'static/index.html'),'utf8'), {url:base,runScripts:'outside-only',pretendToBeVisual:true});
const w = dom.window, d = w.document;
w.TextEncoder = TextEncoder;
w.matchMedia = ()=>({matches:false,addEventListener(){},removeEventListener(){}});
w.HTMLDialogElement.prototype.showModal = function(){this.open=true;};
w.HTMLDialogElement.prototype.close = function(){this.open=false;};
w.fetch = async (url,options={})=>{
  const route = String(url); const headers = {...options.headers,Origin:base};
  requests.push({route,method:options.method || 'GET'});
  return fetch(new URL(route,base),{...options,headers});
};
w.addEventListener('error',e=>errors.push(e.message));
const $ = selector=>d.querySelector(selector);
const pause = ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function idle(){const deadline=Date.now()+120000;while(!$('#busy').hidden){assert(Date.now()<deadline,'UI operation timed out');await pause(25);}await pause(10);}
async function click(selector){const el=$(selector);assert(el,selector+' exists');assert(!el.disabled,selector+' enabled');el.click();await idle();}
function type(selector,value){const el=$(selector);assert(el,selector+' exists');el.value=value;el.dispatchEvent(new w.Event('input',{bubbles:true}));}
function check(selector){const el=$(selector);assert(el,selector+' exists');assert(!el.disabled,selector+' enabled');el.checked=true;el.dispatchEvent(new w.Event('change',{bubbles:true}));}
function record(name){checks.push({name,passed:true});console.log('PASS '+name);}
function uniqueIds(){const ids=[...d.querySelectorAll('[id]')].map(el=>el.id);assert.equal(new Set(ids).size,ids.length);}

(async()=>{
 w.eval(fs.readFileSync(path.join(root,'static/app.js'),'utf8'));await idle();
 assert.equal($('#page-title').textContent,'Create a migration');
 assert($('#analyze').disabled);assert($('[data-step="impact"]').disabled);assert($('[data-step="review"]').disabled);
 assert(!$('.examples-panel').open);assert(!$('#help-dialog').open);uniqueIds();
 record('Own-project entry, collapsed examples, empty-file guidance and locked workflow');
 await click('[data-action="open-help"]');assert($('#help-dialog').open);
 await click('[data-action="close-help"]');assert(!$('#help-dialog').open);
 record('Workspace guide opens and closes without leaving the project');
 $('.examples-panel').open=true;
 await click('[data-action="shared-helper-example"]');
 assert.equal($('[data-source-path]').value,'client.py');
 assert(!$('#analyze').disabled);assert($('#input-readiness').textContent.includes('Ready'));
 record('Guided example loads contracts, source and ready state');
 type('#old-spec','invalid JSON');await click('#analyze');
 assert(!$('#error').hidden);assert.equal($('#old-spec').value,'invalid JSON');
 assert($('#old-spec').closest('details').open);assert.equal(d.activeElement.id,'old-spec');
 record('Malformed contract is preserved, its editor opened and focus moved to the field');
 $('.examples-panel').open=true;await click('[data-action="shared-helper-example"]');
 const name='UI redesign qualification '+Date.now();type('#migration-name',name);
 await click('#analyze');assert.equal($('#page-title').textContent,'Review API changes');
 assert(!$('#error').textContent);assert.equal($('#step-progress').value,2);
 assert($('[data-step="review"]').disabled);assert($('#build-candidate').disabled);
 check('#mapping-confirm');await click('#build-candidate');
 assert.equal($('#page-title').textContent,'Review and approve');
 assert($('.diff').textContent.includes('customer_display_name'));
 assert.equal(d.querySelectorAll('.test-file').length,2);
 assert($('#approve-patch').disabled);uniqueIds();
 record('Contract analysis, confirmation gate, patch review and separate maintained tests');
 check('#tests-confirm');await click('#save-test-plan');
 assert($('.plan-summary').textContent.includes('2 saved test files'));
 check('#patch-confirm');await click('#approve-patch');
 assert.equal($('#page-title').textContent,'Verify the migration');
 assert($('#run-custom').disabled);assert(!$('#run-verification'));
 record('Saved test plan, patch approval and separate custom-execution consent');
 check('#custom-execute-confirm');
 const planText=$('#custom-tests').value;
 const revised=JSON.parse(planText);revised.files[0].content+='\n# pending draft change\n';
 type('#custom-tests',JSON.stringify(revised,null,2));
 assert(!$('#custom-execute-confirm').checked);assert($('#run-custom').disabled);
 type('#custom-tests',planText);
 record('Editing the test draft clears execution consent and blocks stale execution');
 check('#custom-execute-confirm');await click('#run-custom');
 assert(!$('#error').textContent,$('#error').textContent);
 assert($('#view').textContent.includes('Candidate passed supplied isolated checks.'));
 assert($('#view').textContent.includes('1 / 4 passed'));assert($('#view').textContent.includes('4 / 4 passed'));
 assert($('#run-custom').disabled);assert(!$('#custom-execute-confirm').checked);
 record('DOM interactions → real HTTP API → real WSL verification → original 1/4, candidate 4/4');
 await click('[data-step="handoff"]');assert.equal($('#page-title').textContent,'Export for code review');
 assert.equal($('.downloads').querySelectorAll('a').length,3);
 for(const link of $('.downloads').querySelectorAll('a')){
   const response=await fetch(link.href);assert.equal(response.status,200);assert(response.headers.get('Content-Disposition').includes('attachment'));await response.arrayBuffer();
 }
 record('Export page and patch/evidence/activity downloads return real attachments');
 type('#history-search',name);assert.equal($('#history').querySelectorAll('button').length,1);
 type('#history-search','no-match-unique-qualification');assert($('#history').textContent.includes('No matching'));
 type('#history-search','');await click('#new-migration');
 assert.equal($('#page-title').textContent,'Create a migration');assert($('#analyze').disabled);
 record('Searchable history and clean new-migration state');
 $('.examples-panel').open=true;await click('[data-action="sample"]');await click('#analyze');check('#mapping-confirm');await click('#build-candidate');
 assert($('.alternative-checks'));check('#patch-confirm');await click('#approve-patch');
 assert($('#run-verification').disabled);assert(!$('#run-custom'));
 check('#execution-confirm');await click('#run-verification');
 assert(!$('#error').textContent,$('#error').textContent);
 assert($('#view').textContent.includes('Candidate passed the declared fixture checks.'));
 record('Registered sample retains its own fixture mode and confirmation gates');
 await click('#new-migration');$('.examples-panel').open=true;await click('[data-action="response-sample"]');await click('#analyze');
 for(const [selector,value] of [['#semantic-old','/total'],['#semantic-new','/billing/amount_cents'],['#semantic-transform','divide_by_100']]){const el=$(selector);el.value=value;el.dispatchEvent(new w.Event('change',{bubbles:true}));}
 type('#semantic-rationale','Preserve the legacy float amount: new API returns integer cents.');check('#semantic-confirm');await click('#save-semantic');await click('#build-response');
 check('#patch-confirm');await click('#approve-patch');$('#response-data-checks').open=true;
 await click('[data-action="load-response-cases"]');assert($('#response-data-checks').open);assert.equal(d.activeElement.id,'response-examples');
 check('#examples-confirm');await click('[data-action="verify-examples"]');
 assert(!$('#error').textContent,$('#error').textContent);assert($('#view').textContent.includes('Mapping examples passed; application code was not executed.'));
 record('Response mapping and JSON-only checks preserve their scope; loaded examples stay visible');
 uniqueIds();assert.equal(errors.length,0,errors.join('\n'));
 const output={scope:'DOM interaction tests using jsdom with real local API and WSL. No visual browser/layout or native file-picker qualification.',
   checks,passed:checks.length,errors,requests:requests.length,version:$('#version').textContent};
 fs.writeFileSync(path.join(root,'evidence/v1-6-ui-checks.json'),JSON.stringify(output,null,2));

 console.log(JSON.stringify(output,null,2));w.close();
})().catch(error=>{console.error(error);w.close();process.exitCode=1;});
