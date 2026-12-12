(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pretty = value => typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  const clone = value => JSON.parse(JSON.stringify(value));
  const steps = ['inputs','impact','review','verify','handoff'];
  const headings = {
    inputs:['Start with the right context','Understand the impact of a contract change before changing your code.'],
    impact:['Understand what changed','Review the contract evidence and likely affected Python code.'],
    review:['Review the exact patch','See the change, its reason and the checks performed before approving it.'],
    verify:['Check the behavior','Review maintained tests, run them in isolation and inspect their coverage.'],
    handoff:['Take the evidence into review','Download the patch and an honest record of its scope and verification.']
  };
  let status = {}, run = null, step = 'inputs', selectedFinding = null, pending = false;
  let draft = {name:'My API migration',old_spec:{},new_spec:{},files:[{path:'client.py',content:''}]};
  let oldText = '{}', newText = '{}';
  let dirty = false;
  let parkedDraft = null;
  let semanticDraft = null, examplesDraft = null, customDraft = null, isolationStatus = null;

  function say(text) { $('#notice').textContent = text; $('#notice').hidden = !text; }
  function fail(error) {
    const box = $('#error'); box.textContent = error.message || String(error); box.hidden = false;
    if (run && (error.reloadRequired || error.httpStatus === 409 || /stale|reload the migration|review again/i.test(error.message || ''))) {
      const description = document.createElement('p'); description.textContent = 'Reload the saved revision, inspect it, and make a fresh decision. The failed action will not be replayed.'; box.append(description);
      const button = document.createElement('button'); button.className = 'secondary'; button.dataset.action = 'reload-run'; button.textContent = 'Reload saved migration'; box.append(button);
    } else if (error.httpStatus === 403 || /server could not be reached/i.test(error.message || '')) {
      const button = document.createElement('button'); button.className = 'secondary'; button.dataset.action = 'refresh-config'; button.textContent = 'Reconnect to local server'; box.append(button);
    }
    box.focus();
  }
  function clearError() { $('#error').hidden = true; $('#error').textContent = ''; }
  function setBusy(value, text='Working…') {
    pending = value; $('#busy').hidden = !value; $('#busy-label').textContent = text;
    document.querySelectorAll('#view button, #steps button, #new-migration, #refresh-history').forEach(button => button.disabled = value);
    if (!value) updateButtons();
  }
  async function api(url, body) {
    const options = {credentials:'same-origin',headers:{}};
    if (body !== undefined) { options.method = 'POST'; options.headers['Content-Type'] = 'application/json'; options.headers['X-CSRF-Token'] = status.csrf_token || ''; options.body = JSON.stringify(body); }
    let response;
    try { response = await fetch(url, options); } catch (_) { throw new Error('The local server could not be reached. Check that its window is still running, then retry. Your displayed inputs are preserved.'); }
    let data;
    try { data = await response.json(); } catch (_) { throw new Error('The server returned an unreadable response. The action was not confirmed. Refresh this migration before retrying.'); }
    if (!response.ok) { const error = new Error(data.detail || data.error || `Request failed (${response.status}).`); error.httpStatus = response.status; error.reloadRequired = data.reload_required; throw error; }
    return data;
  }
  async function perform(label, task) {
    if (pending) return;
    clearError(); say(''); setBusy(true,label);
    try { await task(); } catch (error) { fail(error); }
    finally { setBusy(false); }
  }
  function badge(value) {
    const label = typeof value === 'boolean' ? (value ? 'Passed' : 'Failed') : String(value || 'not_run');
    const normalized = label.toLowerCase();
    const cls = /^(passed|pass|verified|success|valid)$/.test(normalized) ? 'passed' : /fail|error/.test(normalized) ? 'failed' : /review|unsupported|unresolved/.test(normalized) ? 'review' : '';
    return `<span class="badge ${cls}">${esc(label.replace(/_/g,' '))}</span>`;
  }
  function stageLabel() { return (run?.stage || 'new').replace(/_/g,' '); }
  function findings() { return run?.analysis?.findings || []; }
  function finding() { return findings().find(f => f.id === selectedFinding) || findings().find(f => f.id === run?.candidate?.finding_id); }
  function selection() {
    const all = findings();
    if (!all.some(f => f.id === selectedFinding)) selectedFinding = all.find(f => f.repair_supported)?.id || null;
  }
  function updateButtons() {
    const proposal = $('#build-candidate');
    if (proposal) proposal.disabled = pending || !selectedFinding || !$('#mapping-confirm')?.checked || !finding()?.repair_supported || ($('#use-model')?.checked && !$('#model-consent')?.checked);
    const approve = $('#approve-patch');
    if (approve) approve.disabled = pending || !$('#patch-confirm')?.checked || !customMatchesSaved();
    if ($('#save-test-plan')) $('#save-test-plan').disabled = pending || !$('#tests-confirm')?.checked;
    if ($('#run-custom')) $('#run-custom').disabled = pending || !run?.approved || !customMatchesSaved() || !$('#custom-execute-confirm')?.checked;
    const semanticSave = $('#save-semantic');
    if (semanticSave) { const m = semanticValue(); semanticSave.disabled = pending || !$('#semantic-confirm')?.checked || !m.old_path || !m.new_path || !m.transform || !m.rationale.trim(); }
    const responseBuild = $('#build-response');
    if (responseBuild) { responseBuild.disabled = pending || !semanticMatchesSaved(); $('#semantic-dirty').hidden = semanticMatchesSaved(); }
    const dataCheck = $('#check-response-examples');
    if (dataCheck) dataCheck.disabled = pending || !$('#examples-confirm')?.checked || !$('#response-examples')?.value.trim();
    const verify = $('#run-verification');
    if (verify) verify.disabled = pending || !run?.approved || run?.verification_supported === false || !$('#execution-confirm')?.checked;
  }
  function renderContext() {
    const el = $('#run-context'); el.hidden = !run;
    $('#run-label').textContent = run?.input?.name || run?.name || 'New migration';
    if (!run) return;
    el.innerHTML = `<div><small>MIGRATION</small><strong>${esc(run.input?.name || run.id)}</strong></div><div><small>CONTRACT VERSIONS</small><strong>${esc(run.input?.old_spec?.info?.version || 'Not specified')} → ${esc(run.input?.new_spec?.info?.version || 'Not specified')}</strong></div><div><small>STATE</small><strong>${esc(stageLabel())}</strong></div><div><small>REVIEW REVISION</small><strong>${esc(run.revision)}</strong></div>${dirty ? '<div class="callout warning"><strong>Draft inputs changed.</strong> These results still refer to the saved run. Analyze the revised inputs to create new evidence.</div>' : ''}`;
  }
  function renderHistory() {
    const history = status.runs || [];
    $('#history').innerHTML = history.length ? history.slice(0,10).map(item => `<button data-action="open-run" data-id="${esc(item.id)}"><strong>${esc(item.name || item.input?.name || item.id)}</strong><small>${esc((item.stage || item.status || 'saved').replace(/_/g,' '))}</small></button>`).join('') : '<p>No saved migrations yet.</p>';
  }
  async function refreshStatus() {
    status = await api('/api/status');
    $('#version').textContent = `v${status.version || '1.0'}`;
    $('#mode-label').textContent = status.model?.configured ? 'AI option available · local review' : 'Deterministic mode · local review';
    const provider = $('#provider-help');
    if (provider) provider.textContent = status.model?.configured
      ? `${status.model.provider || 'Selected provider'} is configured for ${status.model.model || 'the selected model'}. Configuration is not a successful connectivity check. If a request fails, check the provider account/key on the server and restart it; return to Impact to retry or prepare a deterministic proposal. No fallback is silently substituted.`
      : 'AI assistance is optional. Start with deterministic generation. To enable AI, the operator configures MIGRATION_PROVIDER (gemini or openai), the matching GEMINI_API_KEY or OPENAI_API_KEY, and optionally MIGRATION_MODEL in the server environment before starting it. Never paste credentials into a source file, specification, evidence export or this browser.';
    renderHistory();
  }
  function parkEditedInputs() {
    if (!dirty) return;
    syncInputs(); parkedDraft = {input:clone(draft),oldText,newText};
    if ($('#restore-draft')) $('#restore-draft').hidden = false;
  }
  function navigate(target, announce=true) {
    if (target !== 'inputs' && !run) { say('Load your inputs and analyze the contracts first.'); return; }
    if (['review','verify','handoff'].includes(target) && !run?.candidate) { say('Confirm a supported mapping and prepare a candidate patch first.'); return; }
    step = target; clearError(); render();
    if (announce) { $('#page-title').setAttribute('tabindex','-1'); $('#page-title').focus(); }
  }
  function loadDraft(input) { draft = clone(input); oldText = pretty(draft.old_spec); newText = pretty(draft.new_spec); dirty = false; }
  function sourcesHTML() {
    return draft.files.map((file,index) => `<div class="source-editor"><div class="source-head"><label class="field full"><span>Relative file path</span><input type="text" data-source-path="${index}" value="${esc(file.path)}" aria-label="Source file ${index+1} relative path"></label><button type="button" class="quiet danger" data-action="remove-file" data-index="${index}">Remove</button></div><label class="field"><span>Python source</span><textarea data-source-content="${index}" spellcheck="false" aria-label="${esc(file.path || 'Python source')}">${esc(file.content)}</textarea></label></div>`).join('');
  }
  function inputView() {
    return `<div class="columns"><div><section class="card"><div class="card-header"><div><div class="section-label">01 / DEFINE YOUR TASK</div><h2>Choose a migration</h2><p>Start with a complete runnable sample, or provide your own contracts and Python files for read-only analysis and candidate review.</p></div></div><button class="primary" data-action="sample">Load registered sample</button><button class="secondary" data-action="response-sample">Load response migration sample</button><button class="secondary" data-action="custom-example">Load custom project + maintained tests</button><button class="secondary" data-action="shared-helper-example">Load shared helper migration + tests</button><details class="detail"><summary>Explore additional migration cases</summary><label class="field"><span>Review-only example</span><select id="example-id"><option value="local-json-alias">Local payload alias · patch review</option><option value="unique-endpoint-method-transport">GET query → POST JSON · patch review</option><option value="nested-response-and-unit-change">Nested response / unit change · manual review</option><option value="new-required-field-without-value">New required business value · manual review</option></select></label><button class="secondary" data-action="load-example">Load review example</button><p class="tiny">These synthetic cases can be analyzed and exported. Custom unittest execution requires a reviewed test plan and qualified Linux isolation.</p></details><p class="tiny">Sample: one HTTPX request-body key changes from <code>user_id</code> to <code>customer_id</code>. Verification executes this registered fixture only.</p><label class="field"><span>Migration name</span><input id="migration-name" type="text" maxlength="120" value="${esc(draft.name)}" placeholder="Billing API v1 to v2"></label><div class="two"><label class="field"><span>Old OpenAPI contract · JSON</span><small>The version currently used by your client.</small><input type="file" id="old-file" accept=".json,application/json" aria-label="Load old OpenAPI JSON file"><textarea id="old-spec" spellcheck="false">${esc(oldText)}</textarea></label><label class="field"><span>New OpenAPI contract · JSON</span><small>The version you want to adopt.</small><input type="file" id="new-file" accept=".json,application/json" aria-label="Load new OpenAPI JSON file"><textarea id="new-spec" spellcheck="false">${esc(newText)}</textarea></label></div><h3>Python source files</h3><p>Paste source or load <code>.py</code> files. Source is analyzed, never executed during analysis or patch generation.</p><label class="field"><span>Replace source list with Python files</span><input type="file" id="source-files" multiple accept=".py,text/x-python"></label><div id="source-editors">${sourcesHTML()}</div><button class="secondary" data-action="add-file">＋ Add Python file</button><div class="callout neutral"><strong>Data boundary</strong><p>Inputs are stored by the local server for this workspace. Source is sent to an external model only if you separately select the AI option and confirm it when preparing a candidate.</p></div>${run ? '<p class="source-change">Editing inputs creates a new analysis. Existing approvals and test results remain attached to their original saved run.</p>' : ''}<div class="actions end"><span class="tiny">JSON OpenAPI 3.0 contracts and Python source.</span><button class="primary" id="analyze" data-action="analyze">Analyze inputs →</button></div></section></div><aside class="rail"><section class="card"><div class="section-label">TASK FIT</div><h3>Know the supported scope</h3><ul class="checklist"><li>Compare old and new contract evidence.</li><li>Locate supported direct HTTP calls with literal payloads.</li><li>Review a request-key rename, including a bounded pure shared helper expanded at its HTTP call site.</li><li>Verify either exact registered first-party sample using actual local execution.</li></ul><div class="callout warning"><strong>Custom project verification</strong><p>Custom source can be analyzed and reviewed. Provide maintained unittest files after preparing a patch. Custom code runs only after Linux isolation passes all boundary checks. No custom shell commands are accepted.</p></div><p class="tiny">Other endpoint moves, array/optional response mappings and dynamic wrappers require manual work. Unsupported or unresolved findings stay visible.</p></section></aside></div>`;
  }
  function usageHTML(usages=[]) {
    if (!usages.length) return '<p class="tiny">No supported direct call site was located for this finding. This does not establish that the application is unaffected.</p>';
    return usages.map(u => `<div class="usage"><strong>${esc(u.path || u.file || 'source')}:${esc(u.line || u.lineno || '?')}</strong>${u.code || u.context || u.snippet ? `<pre>${esc(u.code || u.context || u.snippet)}</pre>` : ''}<p>${esc(u.reason || u.description || 'Candidate usage located by source analysis.')}</p></div>`).join('');
  }
  function evidenceHTML(f) {
    return `<details class="detail"><summary>View contract and source evidence</summary><pre>${esc(pretty(f.evidence || {old_field:f.old_field,new_field:f.new_field,operation:f.operation}))}</pre>${usageHTML(f.usages || [])}</details>`;
  }
  function findingHTML(f) {
    const supported = Boolean(f.repair_supported), chosen = f.id === selectedFinding;
    return `<article class="finding ${chosen ? 'selected' : ''}"><div class="finding-head"><span class="badge ${supported ? 'pending' : 'review'}">${supported ? 'Candidate available' : f.kind === 'response_changed' ? 'Explicit mapping needed' : 'Manual review'}</span><small class="tiny">${esc(f.kind || 'Contract change')}</small></div><h3>${esc(f.title || f.kind?.replace(/_/g,' ') || 'Contract finding')}</h3><div class="operation">${esc(f.operation || 'API operation')}</div>${f.old_field || f.new_field ? `<div class="mapping"><div><small>OLD FIELD</small><code>${esc(f.old_field || '—')}</code></div><b aria-label="to">→</b><div><small>PROPOSED NEW FIELD</small><code>${esc(f.new_field || '—')}</code></div></div>` : ''}<p>${esc(f.reason || f.description || 'Inspect the contract evidence before deciding what needs to change.')}</p>${supported ? `<label class="selection"><input type="radio" name="finding" value="${esc(f.id)}" ${chosen ? 'checked' : ''}><span>Review this mapping<small>Replacement meaning requires your confirmation.</small></span></label>` : ''}${evidenceHTML(f)}</article>`;
  }
  function semanticValue() {
    return {version:1,finding_id:$('#semantic-finding')?.value,old_path:$('#semantic-old')?.value,
      new_path:$('#semantic-new')?.value,transform:$('#semantic-transform')?.value,rationale:$('#semantic-rationale')?.value || ''};
  }
  function semanticMatchesSaved() {
    const current = semanticValue(), saved = run?.semantic_mapping;
    return Boolean(saved && ['finding_id','old_path','new_path','transform','rationale'].every(key => (current[key] || '').trim() === (saved[key] || '').trim()));
  }
  function semanticFormHTML() {
    const responseFindings = findings().filter(f => f.kind === 'response_changed');
    if (!responseFindings.length) return '';
    const saved = run.semantic_mapping;
    const initial = semanticDraft?.run_id === run.id ? semanticDraft : saved || {};
    const f = responseFindings.find(f => f.id === initial.finding_id) || responseFindings[0];
    const options = f.response_mapping_options || {};
    const choices = side => '<option value="">Choose a contract field</option>' + (options[side] || []).map(field => `<option value="${esc(field.path)}" ${initial[side+'_path'] === field.path ? 'selected' : ''}>${esc(field.path)} · ${esc(field.type)} · ${field.required ? 'required' : 'optional — manual policy needed'}</option>`).join('');
    return `<section class="card"><div class="section-label">EXPLICIT RESPONSE SEMANTICS</div><h2>Map the response explicitly</h2>
      <p>Select one old/new field and declare the conversion. Descriptions are evidence; the app does not infer units, rounding or missing-value defaults.</p>
      <label class="field"><span>Response operation</span><select id="semantic-finding">${responseFindings.map(item => `<option value="${esc(item.id)}" ${item.id === f.id ? 'selected' : ''}>${esc(item.operation)} · 200 JSON</option>`).join('')}</select></label>
      ${options.unavailable_reason ? `<div class="callout warning">${esc(options.unavailable_reason)}</div>` : ''}
      <div class="two"><label class="field"><span>Old response field</span><select id="semantic-old">${choices('old')}</select></label><label class="field"><span>New response field</span><select id="semantic-new">${choices('new')}</select></label></div>
      <label class="field"><span>Conversion rule</span><select id="semantic-transform"><option value="">Choose explicitly</option><option value="identity" ${initial.transform === 'identity' ? 'selected' : ''}>Keep the selected value unchanged</option><option value="divide_by_100" ${initial.transform === 'divide_by_100' ? 'selected' : ''}>Integer minor units ÷ 100 → legacy number (float)</option></select></label>
      <label class="field"><span>Business meaning and legacy contract</span><textarea id="semantic-rationale" maxlength="1000" placeholder="Explain the meaning, units and the behavior callers must keep.">${esc(initial.rationale || '')}</textarea></label>
      <label class="selection"><input type="checkbox" id="semantic-confirm"><span>I confirm the field meaning, conversion and legacy return contract<small>Saving clears the active patch, approval and current checks. It does not execute code.</small></span></label>
      <button class="secondary" id="save-semantic" data-action="save-semantic" disabled>Validate and save mapping</button>
      ${saved ? `<div class="callout success"><strong>Saved semantic mapping</strong><p>${esc(run.semantic_mapping_preview?.summary || '')}</p><p>${esc(saved.rationale)}</p><code>${esc(saved.mapping_hash)}</code></div><p id="semantic-dirty" class="tiny" hidden>Unsaved mapping changes: save them before preparing another patch. Existing evidence remains bound to its saved mapping.</p><button class="primary" id="build-response" data-action="build-response">Prepare response patch →</button>` : ''}
      <p class="tiny">This patch covers one selected primitive response path in a declared 200 JSON response. Arrays, optional fields, cross-function response objects and arbitrary formulas require manual work.</p></section>`;
  }
  function semanticReviewHTML(candidate) {
    const m = candidate?.semantic_mapping;
    return m ? `<div class="callout"><strong>Saved semantic decision</strong><p><code>${esc(m.old_path)} → ${esc(m.new_path)}</code></p><p>${esc(m.transform === 'divide_by_100' ? 'Divide integer minor units by 100; preserve a legacy number (float).' : 'Keep the selected JSON value unchanged.')}</p><p>${esc(m.rationale)}</p><p class="tiny">Mapping ${esc(m.mapping_hash)}. Other response paths and application behavior require their own checks.</p></div>` : '';
  }
  function responseExamplesHTML() {
    if (!run.approved || !run.candidate?.semantic_mapping) return '';
    const text = examplesDraft?.run_id === run.id ? examplesDraft.text : run.verification?.mode === 'response_examples' ? pretty(run.verification.examples) : '';
    return `<section class="response-examples"><h3>Check paired response examples safely</h3><p>Evaluate only the saved mapping on JSON data. Uploaded Python and test commands will not run. Supply an independent expected legacy value for each case.</p>
      <button class="secondary" data-action="load-response-cases">Load paired example data</button><p class="tiny">The load button supplies synthetic invoice examples. Replace them with reviewed examples for your own API.</p>
      <label class="field"><span>Paired responses and expected values · JSON</span><textarea id="response-examples" maxlength="64000" placeholder='[{"name":"case-1","old_response":{"total":12.34},"new_response":{"billing":{"amount_cents":1234}},"expected":12.34}]'>${esc(text)}</textarea></label>
      <label class="selection"><input type="checkbox" id="examples-confirm"><span>I reviewed the paired responses and expected legacy values</span></label>
      <button class="secondary" id="check-response-examples" data-action="verify-examples" disabled>Check response examples (no code execution)</button>
      <p class="tiny">Passing these examples does not verify application code. Handoff reflects the most recent check; earlier results remain in activity history.</p></section>`;
  }
  function impactView() {
    const all = findings(), repair = all.filter(f => f.repair_supported), usageCount = all.reduce((n,f) => n + (f.usages?.length || 0),0);
    const coverage = run.analysis?.coverage || [];
    return `<div class="columns"><div><section class="card"><div class="section-label">02 / IMPACT</div><h2>Contract differences with code context</h2><p>Findings identify supported evidence, not a complete guarantee about your application.</p><div class="stats"><div class="stat"><strong>${all.length}</strong><span>Contract findings</span></div><div class="stat"><strong>${usageCount}</strong><span>Candidate usages</span></div><div class="stat"><strong>${repair.length}</strong><span>Automatic proposals</span></div></div>${all.length ? all.map(findingHTML).join('') : '<div class="empty"><div class="empty-icon">⌕</div><h3>No finding in supported analysis</h3><p>No supported contract change was found. Dynamic behavior, unsupported schema constructs or indirect client usage may still need manual inspection.</p></div>'}<details class="detail"><summary>Analysis scope and unresolved coverage</summary><pre>${esc(pretty(coverage))}</pre></details></section>${semanticFormHTML()}${repair.length ? `<section class="card"><div class="section-label">YOUR DECISION</div><h2>Confirm the replacement meaning</h2><p>Contract structure alone does not prove equivalent behavior. Confirm the selected field or operation mapping and preserve the intended meaning of its values.</p><label class="selection"><input type="checkbox" id="mapping-confirm"><span>I confirm this selected mapping<small>This allows candidate preparation. It does not approve source edits or test execution.</small></span></label>${status.model?.configured ? `<div class="callout"><strong>Optional AI-assisted proposal</strong><p>${esc(status.model.provider || 'The configured provider')} · ${esc(status.model.model || 'Configured model')}. Configured access does not itself establish a successful model call.</p><label class="selection"><input type="checkbox" id="use-model"><span>Use AI to propose this supported edit</span></label><div id="model-consent-area" hidden><label class="selection"><input type="checkbox" id="model-consent"><span>I agree to send selected source, contract context, review comments and retry feedback to ${esc(status.model.provider || 'the configured model provider')}<small>The provider receives code needed for this proposal. Keep secrets and restricted source out of these inputs.</small></span></label><label class="field"><span>AI proposal attempt limit</span><select id="proposal-attempts" aria-label="AI proposal attempt limit"><option value="1">1 attempt · no automatic retry</option><option value="2">Up to 2 attempts · 1 validator-feedback retry</option><option value="3">Up to 3 attempts · 2 validator-feedback retries</option></select><small>Only invalid model outputs are retried. Every accepted candidate still needs your approval. Provider failures stop immediately.</small></label></div></div>` : '<div class="callout neutral"><strong>Deterministic proposal mode</strong><p>The supported rename is built with source analysis and an exact edit. No language model is used in this mode.</p></div>'}<div class="actions"><button class="primary" id="build-candidate" data-action="build" disabled>Prepare candidate patch →</button><button class="secondary" data-action="reject-mapping">Leave mapping unresolved</button></div></section>` : ''}</div><aside class="rail"><section class="card"><div class="section-label">WHAT TO REVIEW</div><h3>Does the meaning match?</h3><p>Check the operation, field types, units and code usage. Confirm a field or response mapping only when its declared meaning and conversion match the legacy contract.</p><p>Each candidate is tied to these input bytes. Revised source needs a new analysis.</p><button class="quiet" data-action="edit-inputs">Review or update inputs →</button></section></aside></div>`;
  }
  function diffHTML(diff) {
    return `<pre class="diff" aria-label="Candidate unified diff">${String(diff || '').split('\n').map(line => `<span class="line ${line.startsWith('+++') || line.startsWith('---') || line.startsWith('@@') ? 'meta' : line.startsWith('+') ? 'added' : line.startsWith('-') ? 'removed' : ''}">${esc(line)}</span>`).join('')}</pre>`;
  }
  function checkHTML(checks) {
    if (!checks) return '<p>No static-check results were supplied.</p>';
    if (Array.isArray(checks)) return checks.map(check => typeof check === 'string' ? `<div class="check-row"><span>${esc(check)}</span></div>` : `<div class="check-row"><span>${esc(check.name || check.check || check.kind || 'Check')}</span>${badge(check.status ?? check.passed ?? check.result)}</div>`).join('');
    return Object.entries(checks).map(([key,value]) => `<div class="check-row"><span>${esc(key.replace(/_/g,' '))}</span>${badge(typeof value === 'object' ? value.status ?? value.passed : value)}</div>`).join('');
  }
  function remainingHTML() {
    const remaining = findings().filter(f => f.id !== run?.candidate?.finding_id);
    return remaining.length ? `<div class="callout warning"><strong>${remaining.length} other contract finding${remaining.length === 1 ? '' : 's'} remain outside this patch</strong><p>${remaining.map(f => esc(f.kind?.replace(/_/g,' ') || f.title || f.operation || 'Manual review')).join('; ')}. A checked candidate is not a completed production rollout.</p></div>` : '';
  }
  function reviewView() {
    const c = run.candidate, f = finding(), gen = c.generation || {};
    const originals = new Map(run.input.files.map(file => [file.path,file.content]));
    const changedFiles = c.files.filter(file => file.content !== originals.get(file.path));
    return `<div class="columns"><div><section class="card"><div class="card-header"><div><div class="section-label">03 / EXACT CANDIDATE</div><h2>Inspect the proposed change</h2><p>Original inputs remain unchanged. This candidate exists separately for your review.</p></div>${badge(run.approved ? 'approved' : 'review_required')}</div><div class="pill-row"><span class="badge">${esc(gen.mode?.replace(/_/g,' ') || 'Deterministic proposal')}</span>${gen.model ? `<span class="badge">${esc(gen.model)}</span>` : ''}</div><div class="file-list">${changedFiles.map(file => `<span>${esc(file.path)}</span>`).join('')}</div>${c.blast_radius ? `<details class="detail"><summary>Changed files, call sites and spec-linked edits</summary><pre>${esc(pretty({blast_radius:c.blast_radius,edits:c.edits}))}</pre></details>` : ''}<span class="badge">Rule matched · semantic review required</span>${semanticReviewHTML(c)}${diffHTML(c.diff)}<h3>Why this edit?</h3><p>${esc(gen.explanation || c.explanation || c.rationale || 'The selected request sends the old key. This candidate changes that key to the replacement you confirmed and preserves its value.')}</p>${f ? evidenceHTML(f) : ''}${remainingHTML()}<details class="detail"><summary>Candidate identity and source binding</summary><pre>${esc(pretty({candidate_hash:c.candidate_hash,source_hash:c.source_hash,finding_id:c.finding_id}))}</pre></details></section>${customHTML()}<section class="card"><h2>Your review decision</h2><label class="field"><span>Review comment (optional)</span><textarea id="review-comment" maxlength="2000" placeholder="Describe what needs attention. Feedback cannot authorize unsupported changes or weaken validation."></textarea></label><button class="secondary" data-action="comment">Save review comment</button><p class="tiny">Saving a comment clears approval and earlier check results until you review again. Rejecting preserves the diff and comment in history.</p>${run.approved ? `<div class="callout success"><strong>This exact candidate is approved.</strong><p>A changed candidate requires a new review. Test execution remains a separate decision.</p></div><div class="actions"><button class="primary" data-step="verify">Continue to verification →</button><a class="quiet" href="${runURL()}/patch">Download patch</a></div>` : `<label class="selection"><input type="checkbox" id="patch-confirm"><span>I reviewed and approve this exact candidate for verification<small>Approval applies to this candidate and any saved maintained test plan. It does not merge or overwrite your repository.</small></span></label><div class="actions"><button class="primary" id="approve-patch" data-action="approve" disabled>Approve exact patch →</button><button class="secondary danger" data-action="reject-patch">Reject patch</button></div>`}</section></div><aside class="rail"><section class="card"><div class="section-label">AT PROPOSAL TIME</div><h3>Candidate preparation checks</h3>${run.verification ? '<div class="callout"><strong>Behavior checks have since run.</strong><p>The check record below describes proposal time. See Verify for current results.</p><button class="quiet" data-step="verify">View current verification →</button></div>' : ''}${checkHTML(c.checks)}<p class="tiny">This historical record describes checks when the candidate was prepared. Static checks do not execute the application or establish production behavior.</p></section></aside></div>`;
  }
  function customSeed() { return run?.verification_plan ? {files:run.verification_plan.files,timeout_seconds:run.verification_plan.timeout_seconds} : {files:[{path:'test_application.py',content:'import unittest\n\n# Add maintained behavior assertions for your application here.\n'}],timeout_seconds:10}; }
  function customText() { return customDraft?.run_id === run.id ? customDraft.text : pretty(customSeed()); }
  function customMatchesSaved() { return !customDraft || customDraft.run_id !== run?.id || customDraft.text.trim() === pretty(customSeed()).trim(); }
  function customHTML() {
    const saved = run.verification_plan;
    return `<section class="card"><div class="section-label">CUSTOM PROJECT / OFFLINE CHECKS</div><h2>Review your maintained tests</h2>
      <p>Upload separate <code>test_*.py</code> unittest files, or edit the test plan below. The original and candidate run against the same saved tests. Use mocked API responses; this mode blocks sockets, processes and threads.</p>
      <p class="tiny">Available: Python standard library and bundled HTTPX. No dependency installation or custom commands. Each run has 384 MB memory, 5 CPU seconds, a 2–20 second wall timeout and 32 MB temporary storage. Source and tests are read-only; your repository is not modified.</p>
      <label class="field"><span>Load maintained unittest files</span><input id="custom-test-files" type="file" accept=".py" multiple></label>
      <label class="field"><span>Test plan JSON · relative file names, source and timeout_seconds</span><textarea id="custom-tests" spellcheck="false" rows="14">${esc(customText())}</textarea></label>
      <label class="selection"><input type="checkbox" id="tests-confirm"><span>I reviewed these tests and the offline execution limits<small>Saving clears approval and previous results. Tests are kept separate from generated application changes.</small></span></label>
      <button id="save-test-plan" class="secondary" data-action="save-test-plan" disabled>Save reviewed test plan</button>
      ${saved ? `<p>Saved test plan <code>${esc(run.verification_plan_hash)}</code> · ${saved.files.length} file(s) · ${saved.timeout_seconds}s per comparison.</p>` : '<p class="tiny">Save a test plan before approving the patch for custom execution.</p>'}
      <div class="actions"><button class="secondary" data-action="isolation-doctor">Check Linux isolation</button></div>
      ${isolationStatus ? `<div class="callout success"><strong>Isolation qualification passed</strong><p>${Object.keys(isolationStatus.checks || {}).length} boundary checks passed. Every execution checks the boundary again.</p><details><summary>Qualification evidence</summary><pre>${esc(pretty(isolationStatus))}</pre></details></div>` : '<p class="tiny">Requires WSL2 Ubuntu on Windows, or Linux x86-64, with Python 3 and bubblewrap. Missing isolation blocks execution and preserves your patch.</p>'}
      ${saved && run.approved ? `<label class="selection"><input type="checkbox" id="custom-execute-confirm"><span>Run this approved patch and saved tests in qualified Linux isolation<small>No source or credentials are sent to a cloud service. Original and candidate are checked in separate fresh environments.</small></span></label><button class="primary" id="run-custom" data-action="verify-custom" disabled>Run isolated custom checks</button>` : saved ? '<p>Return to Review and approve the patch with this saved test plan before running it.</p>' : ''}</section>`;
  }
  function runURL() { return '/api/runs/' + encodeURIComponent(run.id); }
  function matrixHTML(verification) {
    const rows = verification.matrix || verification.comparisons || [];
    if (!Array.isArray(rows) || !rows.length) return `<pre>${esc(pretty(verification))}</pre>`;
    return `<div class="table-wrap"><table><thead><tr><th>${verification.mode === 'response_examples' ? 'Response example comparison' : 'Client / contract'}</th><th>Result</th><th>Evidence</th></tr></thead><tbody>${rows.map(row => `<tr><td><strong>${esc(row.name || row.label || row.scenario || `${row.client || row.source || ''} / ${row.api || row.contract || ''}`)}</strong></td><td>${badge(row.status ?? (typeof row.passed === 'number' ? (row.failed === 0 ? 'passed' : 'failed') : row.passed ?? row.result))}${typeof (row.total ?? row.tests) === 'number' ? `<p class="tiny">${esc(row.passed)} / ${esc(row.total ?? row.tests)} passed</p>` : ''}</td><td>${row.summary || row.detail ? esc(row.summary || row.detail) : `<details><summary>Check details and logs</summary><pre>${esc(pretty(row))}</pre></details>`}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function resultHTML() {
    const v = run.verification;
    if (!v) return '<div class="callout neutral"><strong>Behavior checks have not run.</strong><p>Patch generation and approval are not execution results.</p></div>';
    if (v.mode === 'response_examples') return `<div class="callout ${v.status === 'data_passed' ? 'success' : 'warning'}"><strong>${v.status === 'data_passed' ? 'Mapping examples passed; application code was not executed.' : 'Response examples failed; application code was not executed.'}</strong><p>${esc(v.reason)}</p></div>${matrixHTML(v)}<details class="detail"><summary>Response example check record</summary><pre>${esc(pretty(v))}</pre></details>`;
    if (v.mode === 'isolated_custom_unittest') return `<div class="callout ${v.status === 'passed' ? 'success' : 'warning'}"><strong>${v.status === 'passed' ? 'Candidate passed supplied isolated checks.' : 'Custom checks failed or did not complete.'}</strong><p>${esc(v.scope)}</p><p>${v.regression_demonstrated ? 'Original failed; candidate passed the same tests.' : 'A migration regression was not demonstrated by these comparisons. Review test coverage.'}</p></div>${matrixHTML(v)}<details><summary>Isolation, limits and complete execution evidence</summary><pre>${esc(pretty(v))}</pre></details>`;
    const passed = v.status === 'passed';
    return `<div class="callout ${passed ? 'success' : 'warning'}"><strong>${passed ? 'Candidate passed the declared fixture checks.' : v.status === 'unsupported' ? 'Verification is unavailable for this input.' : 'Inspect the verification outcome.'}</strong><p>${esc(v.summary || v.reason || 'These results describe the declared local fixture and checks. They do not establish behavior outside that scope.')}</p></div>${matrixHTML(v)}<details class="detail"><summary>Execution logs and full verification record</summary><pre>${esc(pretty(v))}</pre></details>`;
  }
  function verifyView() {
    return `<div class="columns"><div><section class="card"><div class="section-label">04 / BEHAVIOR CHECKS</div><h2>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'Check the approved mapping examples' : 'Verify the approved candidate'}</h2><p>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'Check paired JSON responses and explicit expected legacy values. Application code will not execute.' : run.verification_plan ? 'Custom verification runs the original and candidate against the same supplied tests in separate qualified Linux environments.' : 'Verification compares the original and candidate against registered old/new API behavior using independent checks.'}</p>${!run.approved ? '<div class="callout warning"><strong>Approval needed</strong><p>Review and approve the exact patch before running any consumer code.</p></div><button class="primary" data-step="review">Review candidate →</button>' : ''}<div class="callout neutral"><strong>Execution scope</strong><p>Choose registered fixture checks, JSON mapping examples, or supplied offline unittest checks in qualified Linux isolation. Each result identifies what executed.</p></div>${run.verification_supported === false ? `<div class="callout warning"><strong>Custom project: use isolated checks below</strong><p>${esc(run.verification_plan ? 'Saved maintained tests can execute using the isolated custom checks panel.' : 'You can export the candidate and evidence for testing in your own reviewed development environment.')}</p></div>` : ''}${resultHTML()}${run.approved && run.verification_supported !== false ? `<label class="selection"><input type="checkbox" id="execution-confirm"><span>Run the registered fixture checks for this approved candidate<small>Execute the reviewed sample client locally against the old and new fixture APIs. Verification tests remain independent of the proposed patch.</small></span></label><div class="actions"><button class="primary" id="run-verification" data-action="verify" disabled>${run.verification ? 'Run checks again' : 'Run verification'}</button></div>` : ''}${responseExamplesHTML()}${remainingHTML()}${customHTML()}<div class="actions"><button class="secondary" data-step="review">← Review patch</button><button class="primary" data-step="handoff">Prepare handoff →</button></div></section></div><aside class="rail"><section class="card"><h3>Read each result in context</h3>${run.verification_plan ? '<p>Original and candidate use the same saved tests. A failing original and passing candidate demonstrate the declared regression. Both passing means that regression was not demonstrated. Coverage depends on your assertions; skipped, empty, timed out and failed candidate checks cannot pass.</p>' : ''}<ul class="checklist" ${run.verification_plan ? 'hidden' : ''}><li>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'Old response values should match the explicit legacy expectations.' : 'Original / old should establish the fixture baseline.'}</li><li>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'Mapped new response values should match the same expectations.' : 'Original / new should reproduce the migration break.'}</li><li>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'Missing paths, incompatible primitive types and value mismatches must fail.' : 'Candidate / new should restore the declared behavior.'}</li><li>${run.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan ? 'No uploaded Python executes. Expected values are supplied by the operator.' : 'Skipped, failed or unsupported checks remain visible.'}</li></ul><p class="tiny">A finished job may report a failure. Production rollout, webhooks and real data are not checked by this fixture.</p></section></aside></div>`;
  }
  function handoffView() {
    return `<div class="columns"><div><section class="card"><div class="section-label">05 / REVIEW HANDOFF</div><h2>Bring the evidence to your reviewer</h2><p>Download a candidate patch and the recorded inputs, decisions and checks. No commit, pull request, merge or production deployment is created.</p><div class="pill-row">${badge(run.approved ? 'approved' : 'not_approved')}${badge(run.verification?.status || 'not_run')}</div>${resultHTML()}${remainingHTML()}<div class="downloads">${run.verification?.mode === 'registered_response_behavior' ? `<a href="${runURL()}/junit"><span>Download comparison checks · JUnit XML<small>Includes the expected original/new failure comparison.</small></span><span aria-hidden="true">↓</span></a>` : ''}<a href="${runURL()}/trace"><span>Download activity trace · JSONL<small>Analysis, proposal attempts, review decisions and checks. Corruption detection only; no authenticated identity.</small></span><span aria-hidden="true">↓</span></a><a href="${runURL()}/patch"><span>Download candidate patch<small>Unified diff for review and application in your own environment.</small></span><span aria-hidden="true">↓</span></a><a href="${runURL()}/export"><span>Download review evidence · JSON<small>Includes source, contracts, candidate and actual status. Treat it as private project data.</small></span><span aria-hidden="true">↓</span></a></div><div class="callout warning"><strong>Next: your normal review and release process</strong><p>Review unresolved findings, run the relevant application tests in your environment, and coordinate rollout. This workspace has not changed your source repository.</p></div><div class="actions"><button class="secondary" data-step="verify">← Inspect checks</button><button class="primary" data-action="new">Start another migration</button></div></section></div><aside class="rail"><section class="card"><h3>Review package checklist</h3><ul class="checklist"><li>Old and new contracts</li><li>Original source snapshot</li><li>Selected mapping and exact diff</li><li>Candidate approval state</li><li>Actual checks or explicit not-run status</li><li>Remaining support limitations</li></ul></section></aside></div>`;
  }
  function activityHTML() {
    if (!run) return '';
    const comments = run.review_feedback || [];
    const failures = run.generation_failures || [];
    return `<section class="card activity"><details><summary>Activity & review history · ${(run.events || []).length} events</summary>
      <p class="tiny">Saved per-file states describe this candidate. No original repository files are applied. Hashes detect corruption, not operator identity.</p>
      ${(run.file_states || []).map(item => `<div class="check-row"><code>${esc(item.path)}</code>${badge(item.state)}</div>`).join('')}
      ${comments.length ? `<h3>Developer review comments</h3>${comments.map(item => `<blockquote><p>${esc(item.comment)}</p><small>${esc(item.at)}</small></blockquote>`).join('')}` : ''}
      <ol class="timeline">${(run.events || []).map(event => `<li><strong>${esc(event.action.replace(/_/g,' '))}</strong><small> · revision ${esc(event.revision)} · ${esc(event.at)}</small>${event.state ? `<p>${esc(event.state)}${event.candidate_hash ? ` · candidate ${esc(event.candidate_hash.slice(0,12))}` : ''}</p>` : ''}</li>`).join('')}</ol>
      <details class="detail"><summary>All candidate attempts, checks and rejected diffs</summary><pre>${esc(pretty(run.candidate_history || []))}</pre></details>
      ${failures.length ? `<details class="detail"><summary>Failed model proposal actions · ${failures.length}</summary><pre>${esc(pretty(failures))}</pre></details>` : ''}
      <a href="${runURL()}/trace">Download activity trace · JSONL</a>
    </details></section>`;
  }
  function render() {
    let [title,description] = headings[step]; if (step === 'verify' && run?.candidate?.semantic_mapping && !run.verification_supported && !run.verification_plan) { title = 'Check your response examples'; description = 'Evaluate the saved mapping on JSON data without running uploaded Python.'; } $('#page-title').textContent = title; $('#page-description').textContent = description;
    document.querySelectorAll('#steps [data-step]').forEach(button => { button.classList.toggle('active',button.dataset.step === step); if (button.dataset.step === step) button.setAttribute('aria-current','step'); else button.removeAttribute('aria-current'); });
    renderContext(); selection();
    $('#view').innerHTML = ({inputs:inputView,impact:impactView,review:reviewView,verify:verifyView,handoff:handoffView})[step]() + activityHTML();
    updateButtons();
  }
  function syncInputs() {
    if (step !== 'inputs') return;
    draft.name = $('#migration-name').value; oldText = $('#old-spec').value; newText = $('#new-spec').value;
    document.querySelectorAll('[data-source-path]').forEach(el => { draft.files[Number(el.dataset.sourcePath)].path = el.value; });
    document.querySelectorAll('[data-source-content]').forEach(el => { draft.files[Number(el.dataset.sourceContent)].content = el.value; });
  }
  function parseInput() {
    syncInputs();
    let oldSpec,newSpec;
    try { oldSpec = JSON.parse(oldText); } catch (error) { $('#old-spec').focus(); throw new Error('Old contract is not valid JSON. Correct it or load a JSON OpenAPI file. ' + error.message); }
    try { newSpec = JSON.parse(newText); } catch (error) { $('#new-spec').focus(); throw new Error('New contract is not valid JSON. Correct it or load a JSON OpenAPI file. ' + error.message); }
    if (!draft.name.trim()) throw new Error('Give this migration a name so you can identify it in history.');
    if (!draft.files.length || draft.files.some(file => !file.path.trim() || !file.content.trim())) throw new Error('Provide a relative Python file path and source content for each file, or remove empty files.');
    return {...clone(draft),old_spec:oldSpec,new_spec:newSpec};
  }
  async function acceptRun(value,target) { run = value.run || value; semanticDraft = null; customDraft = null; loadDraft(run.input || draft); selection(); navigate(target); await refreshStatus(); }
  async function action(name,target) {
    switch (name) {
      case 'shared-helper-example': return perform('Loading the shared invoice helper project…',async () => { parkEditedInputs(); const value = await api('/api/shared-helper-example'); run = null; selectedFinding = null; loadDraft(value.input); customDraft = {run_id:null,text:pretty(value.plan)}; step = 'inputs'; render(); say('Existing synthetic invoice project loaded with its original test and three added new-contract behavior tests. Analyze and review the customer_name → customer_display_name mapping. Only the HTTP call site is expanded; the shared helper stays unchanged.'); });
      case 'custom-example': return perform('Loading a custom project and separate maintained tests…',async () => { parkEditedInputs(); const value = await api('/api/custom-example'); run = null; selectedFinding = null; loadDraft(value.input); customDraft = {run_id:null,text:pretty(value.plan)}; step = 'inputs'; render(); say('Custom billing project loaded. Analyze, explicitly map /total to /billing/amount_cents with division by 100, then prepare a patch. Separate maintained tests will be available in Review.'); });
      case 'save-test-plan': return perform('Validating and saving maintained tests…',async () => { const text = $('#custom-tests').value; customDraft = {run_id:run.id,text}; const value = await api(runURL()+'/verification-plan',{revision:run.revision,plan_json:text,tests_reviewed:$('#tests-confirm').checked}); await acceptRun(value,'review'); say('Test plan saved. Review and approve the exact patch with this plan. Previous approval and current results were cleared.'); });
      case 'isolation-doctor': return perform('Checking the Linux isolation boundary…',async () => { isolationStatus = null; const value = await api('/api/isolation/doctor',{}); isolationStatus = value; render(); say('Isolation boundary checks passed. Each custom execution requalifies independently.'); });
      case 'verify-custom': return perform('Running original and candidate in separate isolated environments…',async () => { const value = await api(runURL()+'/verify-custom',{revision:run.revision,verification_plan_hash:run.verification_plan_hash,execute_confirmed:$('#custom-execute-confirm').checked}); await acceptRun(value,'verify'); say('Isolated custom checks finished. Inspect both comparisons, logs and the declared test coverage.'); });
      case 'response-sample': return perform('Loading the registered response migration…',async () => { parkEditedInputs(); const value = await api('/api/response-sample'); run = null; semanticDraft = null; examplesDraft = null; selectedFinding = null; loadDraft(value); step = 'inputs'; render(); say('Registered two-file invoice example loaded. Analyze, choose an explicit response mapping and review its patch before verification.'); });
      case 'save-semantic': return perform('Validating and saving the explicit semantic decision…',async () => { const tests = customDraft?.run_id === run.id ? customDraft.text : null; const mapping = semanticValue(); const result = await api(runURL()+'/map-response',{revision:run.revision,finding_id:mapping.finding_id,mapping,semantics_confirmed:$('#semantic-confirm').checked}); await acceptRun(result,'impact'); if (tests) customDraft = {run_id:run.id,text:tests}; say('Mapping saved. Any prior patch, approval and current verification were cleared. Prepare and review a new exact response patch.'); });
      case 'build-response': return perform('Preparing the explicit response patch…',async () => { if (!semanticMatchesSaved()) throw new Error('Save your mapping changes before preparing a patch.'); const tests = customDraft?.run_id === run.id ? customDraft.text : null; const result = await api(runURL()+'/candidate',{revision:run.revision,finding_id:run.semantic_mapping.finding_id,mapping_confirmed:true}); selectedFinding = run.semantic_mapping.finding_id; await acceptRun(result,'review'); if (tests) { customDraft = {run_id:run.id,text:tests}; render(); } });
      case 'load-response-cases': return perform('Loading synthetic paired response examples…',async () => { examplesDraft = {run_id:run.id,text:pretty(await api('/api/response-example-cases'))}; render(); say('Synthetic invoice examples loaded. Review or replace the responses and expected legacy values before checking.'); });
      case 'verify-examples': return perform('Checking JSON mapping examples without running uploaded code…',async () => { examplesDraft = {run_id:run.id,text:$('#response-examples').value}; const result = await api(runURL()+'/verify-examples',{revision:run.revision,examples_json:examplesDraft.text,examples_confirmed:$('#examples-confirm').checked}); await acceptRun(result,'verify'); say('JSON example check finished. Application code was not executed.'); });
      case 'sample': return perform('Loading registered sample…',async () => { parkEditedInputs(); const input = await api('/api/sample'); run = null; selectedFinding = null; loadDraft(input.input || input); step = 'inputs'; render(); say('Registered sample loaded. Inspect the contracts and source, then choose Analyze inputs.' + (parkedDraft ? ' Your earlier edited inputs can be restored from Scope & help.' : '')); });
      case 'load-example': return perform('Loading review-only migration example…',async () => { const value = await api('/api/examples/'+encodeURIComponent($('#example-id').value)); parkEditedInputs(); run = null; selectedFinding = null; loadDraft(value); step = 'inputs'; render(); say('Review-only example loaded. Analyze it to inspect supported edits or manual-review findings. This example will not execute on the host.'); });
      case 'analyze': return perform('Comparing contracts and locating Python usage…',async () => { const input = parseInput(); const tests = customDraft?.run_id === null ? customDraft.text : null; const result = await api('/api/analyze',{input}); await acceptRun(result,'impact'); if (tests) customDraft = {run_id:run.id,text:tests}; });
      case 'build': return perform($('#use-model')?.checked ? 'Requesting and validating the AI proposal…' : 'Preparing and validating the candidate…',async () => { const tests = customDraft?.run_id === run.id ? customDraft.text : null; const useModel = Boolean($('#use-model')?.checked); const consent = Boolean($('#model-consent')?.checked); const result = await api(runURL()+'/candidate',{revision:run.revision,finding_id:selectedFinding,mapping_confirmed:$('#mapping-confirm').checked,use_model:useModel,model_consent:consent,proposal_attempts:Number($('#proposal-attempts')?.value || 1)}); await acceptRun(result,'review'); if (tests) { customDraft = {run_id:run.id,text:tests}; render(); } });
      case 'approve': return perform('Recording approval of this exact candidate…',async () => { const result = await api(runURL()+'/approve',{revision:run.revision,candidate_hash:run.candidate.candidate_hash,semantic_mapping_hash:run.candidate.semantic_mapping_hash || null,verification_plan_hash:run.verification_plan_hash || null,reviewed:$('#patch-confirm').checked}); await acceptRun(result,'verify'); });
      case 'verify': return perform('Executing registered fixture checks…',async () => { const result = await api(runURL()+'/verify',{revision:run.revision,execute_confirmed:$('#execution-confirm').checked}); await acceptRun(result,'verify'); say('Verification finished. Inspect every comparison and its declared scope.'); });
      case 'reject-mapping': selectedFinding = null; $('#mapping-confirm').checked = false; document.querySelectorAll('input[name=finding]').forEach(el => el.checked = false); say('Mapping left unresolved. No new candidate was prepared. Choose a supported mapping when you are ready.'); updateButtons(); return;
      case 'comment': return perform('Saving review feedback and clearing previous approval…',async () => { const result = await api(runURL()+'/comment',{revision:run.revision,review_comment:$('#review-comment').value}); await acceptRun(result,'review'); say('Review comment saved. Inspect and explicitly approve the candidate again; the comment cannot expand the supported edit.'); });
      case 'reject-patch': return perform('Recording rejection of the candidate…',async () => { const result = await api(runURL()+'/reject',{revision:run.revision,review_comment:$('#review-comment')?.value || ''}); await acceptRun(result,'impact'); say('Candidate rejected and its approval cleared. No source files were changed. Confirm a mapping to prepare another candidate, or update the inputs.'); });
      case 'edit-inputs': navigate('inputs'); say('Update source or contracts, then analyze again. A new run will require its own review and approval.'); return;
      case 'add-file': syncInputs(); draft.files.push({path:`client_${draft.files.length+1}.py`,content:''}); dirty = true; render(); return;
      case 'remove-file': syncInputs(); draft.files.splice(Number(target.dataset.index),1); dirty = true; render(); return;
      case 'open-run': return perform('Opening saved migration…',async () => { parkEditedInputs(); const value = await api('/api/runs/'+encodeURIComponent(target.dataset.id)); await acceptRun(value,(value.run || value).verification ? 'verify' : (value.run || value).candidate ? 'review' : 'impact'); if (parkedDraft) say('Saved migration opened. Earlier edited inputs remain available under Scope & help for this browser session.'); });
      case 'reload-run': return perform('Reloading saved migration…',async () => { await refreshStatus(); const value = await api(runURL()); await acceptRun(value,(value.run || value).verification ? 'verify' : (value.run || value).candidate ? 'review' : 'impact'); say('Latest saved revision loaded. Inspect it before making another approval or execution decision.'); });
      case 'refresh-config': return perform('Reconnecting to the local workspace…',async () => { await refreshStatus(); say('Local server configuration refreshed. Your inputs and current view are preserved. Retry the action when you are ready.'); });
      case 'restore-draft': if (!parkedDraft) return; run = null; selectedFinding = null; draft = clone(parkedDraft.input); oldText = parkedDraft.oldText; newText = parkedDraft.newText; dirty = true; navigate('inputs'); say('Edited inputs restored. Analyze them to create a new saved migration. This draft exists only in the current browser session.'); return;
      case 'new': parkEditedInputs(); run = null; selectedFinding = null; draft = {name:'My API migration',old_spec:{},new_spec:{},files:[{path:'client.py',content:''}]}; oldText = '{}'; newText = '{}'; dirty = false; navigate('inputs'); say('New migration started. Saved migrations remain available in history.' + (parkedDraft ? ' Earlier edited inputs can be restored from Scope & help.' : '')); return;
    }
  }
  document.addEventListener('input', event => {
    if (event.target.id === 'custom-tests') { customDraft = {run_id:run.id,text:event.target.value}; if ($('#tests-confirm')) $('#tests-confirm').checked = false; if ($('#custom-execute-confirm')) $('#custom-execute-confirm').checked = false; if ($('#patch-confirm')) $('#patch-confirm').checked = false; }
    if (event.target.id?.startsWith('semantic-') && event.target.id !== 'semantic-confirm') { semanticDraft = {...semanticValue(),run_id:run.id}; if ($('#semantic-confirm')) $('#semantic-confirm').checked = false; }
    if (event.target.id === 'response-examples') { examplesDraft = {run_id:run.id,text:event.target.value}; if ($('#examples-confirm')) $('#examples-confirm').checked = false; }
  });
  document.addEventListener('change', event => {
    if (event.target.id === 'semantic-finding') { semanticDraft = {run_id:run.id,finding_id:event.target.value}; render(); }
    else if (event.target.id?.startsWith('semantic-') && event.target.id !== 'semantic-confirm') { semanticDraft = {...semanticValue(),run_id:run.id}; if ($('#semantic-confirm')) $('#semantic-confirm').checked = false; }
    updateButtons();
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('button'); if (!button || pending) return;
    if (button.dataset.step) { if (step === 'inputs') syncInputs(); navigate(button.dataset.step); }
    else if (button.dataset.action) action(button.dataset.action,button);
    else if (button.id === 'new-migration') action('new',button);
    else if (button.id === 'refresh-history') perform('Refreshing history…',refreshStatus);
  });
  document.addEventListener('input',event => {
    if (step === 'inputs' && event.target.closest('#view')) { dirty = true; renderContext(); }
    if (event.target.id === 'use-model') { $('#model-consent-area').hidden = !event.target.checked; if (!event.target.checked) $('#model-consent').checked = false; }
    updateButtons();
  });
  document.addEventListener('change',event => {
    const el = event.target;
    if (el.name === 'finding') { selectedFinding = el.value; render(); }
    if (el.id === 'custom-test-files') perform('Reading maintained tests…',async () => {
      const files = [...el.files]; if (!files.length) return;
      if (files.length > 20 || files.reduce((n,f)=>n+f.size,0) > 128000 || files.some(f=>!/^test_[A-Za-z0-9_]{1,80}\.py$/.test(f.name))) throw new Error('Choose 1–20 test_*.py files totaling at most 128 KB. Existing draft is preserved.');
      const value = {files:await Promise.all(files.map(async f=>({path:f.name,content:await f.text()}))),timeout_seconds:10};
      customDraft = {run_id:run.id,text:pretty(value)}; render(); say('Tests loaded. Review and save this plan, then approve the patch again.');
    });
    if (['old-file','new-file','source-files'].includes(el.id)) perform('Reading selected files locally…',async () => {
      syncInputs();
      if (el.id === 'source-files') {
        const selected = [...el.files];
        if (!selected.length) return;
        if (selected.length > 30 || selected.reduce((n,file) => n + file.size,0) > 256000) throw new Error('Choose at most 30 Python files totaling no more than 256 KB. The previous source list is preserved.');
        const names = selected.map(file => file.name.toLowerCase());
        if (new Set(names).size !== names.length) throw new Error('Selected source files have duplicate names. Load distinct files or paste them with unique relative paths. The previous source list is preserved.');
        if (selected.some(file => !file.name.endsWith('.py'))) throw new Error('Choose Python .py source files. The previous source list is preserved.');
        const files = await Promise.all(selected.map(async file => ({path:file.name,content:await file.text()}))); draft.files = files;
      } else if (el.files[0]) {
        if (el.files[0].size > 1000000) throw new Error('Choose a JSON contract smaller than 1 MB. The previous contract is preserved.');
        const text = await el.files[0].text(); try { JSON.parse(text); } catch (error) { throw new Error(`${el.id === 'old-file' ? 'Old' : 'New'} contract file is not valid JSON: ${error.message}. The previous contract is preserved.`); } if (el.id === 'old-file') oldText = text; else newText = text;
      }
      dirty = true; render(); say('Files loaded locally. Analyze inputs to create a new recorded migration.');
    });
    updateButtons();
  });
  const narrowScreen = window.matchMedia('(max-width:700px)');
  function setHistoryLayout() { $('#recent-migrations').open = !narrowScreen.matches; }
  setHistoryLayout();
  narrowScreen.addEventListener('change',setHistoryLayout);
  render();
  perform('Connecting to the local workspace…',async () => { await refreshStatus(); render(); });
})();
