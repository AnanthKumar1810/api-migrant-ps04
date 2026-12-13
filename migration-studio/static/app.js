(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pretty = value => typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  const clone = value => JSON.parse(JSON.stringify(value));
  const steps = ['inputs','impact','review','verify','handoff'];
  const headings = {
    inputs:['Create a migration','Add the current API contract, its replacement, and the Python code that uses it.'],
    impact:['Review API changes','Understand the impact, inspect the evidence, and confirm the intended mapping.'],
    review:['Review and approve','Inspect the exact change and maintained tests before making your decision.'],
    verify:['Verify the migration','Run the approved checks and compare the original and proposed behavior.'],
    handoff:['Export for code review','Take the patch, decisions and verification evidence into your normal review process.']
  };
  let status = {}, run = null, step = 'inputs', selectedFinding = null, pending = false;
  let draft = {name:'My API migration',old_spec:{},new_spec:{},files:[]};
  let oldText = '{}', newText = '{}', contractNames = {old:null,new:null};
  let dirty = false, fieldToFocus = null, pendingFocus = null;
  let parkedDraft = null;
  let semanticDraft = null, examplesDraft = null, customDraft = null, isolationStatus = null;

  const iconPaths = {"branch": "<path d=\"M6 3v12a4 4 0 0 0 4 4h3M6 8h8a4 4 0 0 0 4-4V3\"/><circle cx=\"6\" cy=\"3\" r=\"2\"/><circle cx=\"18\" cy=\"3\" r=\"2\"/><circle cx=\"16\" cy=\"19\" r=\"2\"/>", "file": "<path d=\"M14 2H5v20h14V7zM14 2v6h5M8 12h8M8 16h6\"/>", "code": "<path d=\"m8 6-6 6 6 6m8-12 6 6-6 6m-3-16-2 20\"/>", "shield": "<path d=\"m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6zM8 12l3 3 5-6\"/>", "folder": "<path d=\"M3 6h7l2 3h9v11H3zM3 9V4h7l2 2h8v3\"/>", "help": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M9 9a3 3 0 0 1 6 0c0 2-3 2-3 5m0 3h.01\"/>", "plus": "<path d=\"M12 5v14M5 12h14\"/>", "refresh": "<path d=\"M20 8a8 8 0 1 0 0 8M20 3v5h-5\"/>", "arrow": "<path d=\"M4 12h16m-6-6 6 6-6 6\"/>", "download": "<path d=\"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5\"/>", "clock": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 6v6l4 2\"/>"};
  function icon(name) { return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${iconPaths[name] || iconPaths.file}</svg>`; }
  function focusField(id) {
    const element = $('#'+id); if (!element) return;
    for (let parent = element.parentElement; parent; parent = parent.parentElement) if (parent.tagName === 'DETAILS') parent.open = true;
    if (pending) { pendingFocus = id; return; }
    element.focus();
  }
  function navigationState() {
    const done = {inputs:Boolean(run),impact:Boolean(run?.candidate),review:Boolean(run?.approved),verify:Boolean(run?.verification),handoff:false};
    document.querySelectorAll('#steps [data-step]').forEach(button => {
      const key = button.dataset.step;
      const locked = key !== 'inputs' && (!run || ['review','verify','handoff'].includes(key) && !run.candidate);
      button.disabled = pending || locked;
      button.classList.toggle('complete',done[key] && key !== step);
      button.title = locked ? (run ? 'Prepare a candidate patch to unlock this step.' : 'Analyze project files to unlock this step.') : '';
      const marker = button.querySelector('.nav-lock'); if (marker) marker.textContent = locked ? '—' : done[key] && key !== step ? '✓' : '';
    });
    $('#step-label').textContent = `Step ${steps.indexOf(step)+1} of ${steps.length}`;
    $('#step-progress').value = steps.indexOf(step)+1;
    $('#page-eyebrow').textContent = {inputs:'PROJECT WORKSPACE',impact:'CHANGE ANALYSIS',review:'REVIEW & APPROVAL',verify:'BEHAVIOR VERIFICATION',handoff:'REVIEW PACKAGE'}[step];
  }
  function freezeControls(value) {
    document.querySelectorAll('#view button,#view input,#view select,#view textarea,#steps button,#new-migration,#refresh-history,#history button,#history-search').forEach(element => {
      if (value) { if (!('busyDisabled' in element.dataset)) element.dataset.busyDisabled = String(element.disabled); element.disabled = true; }
      else if ('busyDisabled' in element.dataset) { element.disabled = element.dataset.busyDisabled === 'true'; delete element.dataset.busyDisabled; }
    });
  }
  function say(text) { $('#notice').textContent = text; $('#notice').hidden = !text; }
  function fail(error) {
    const box = $('#error'); box.textContent = error.message || String(error); box.hidden = false;
    if (run && (error.reloadRequired || error.httpStatus === 409 || /stale|reload the migration|review again/i.test(error.message || ''))) {
      const description = document.createElement('p'); description.textContent = 'Reload the saved revision, inspect it, and make a fresh decision. The failed action will not be replayed.'; box.append(description);
      const button = document.createElement('button'); button.className = 'secondary'; button.dataset.action = 'reload-run'; button.textContent = 'Reload saved migration'; box.append(button);
    } else if (error.httpStatus === 403 || /server could not be reached/i.test(error.message || '')) {
      const button = document.createElement('button'); button.className = 'secondary'; button.dataset.action = 'refresh-config'; button.textContent = 'Reconnect to local server'; box.append(button);
    }
    fieldToFocus = error.fieldId || (/^old_spec:/.test(error.message || '') ? 'old-spec' : /^new_spec:/.test(error.message || '') ? 'new-spec' : null);
    if (!fieldToFocus) box.focus();
  }
  function clearError() { $('#error').hidden = true; $('#error').textContent = ''; document.querySelectorAll('#view [aria-invalid]').forEach(el=>{el.removeAttribute('aria-invalid');el.removeAttribute('aria-describedby');}); }
  function setBusy(value, text='Working…') {
    pending = value; $('#busy').hidden = !value; $('#busy-label').textContent = text;
    $('#view').setAttribute('aria-busy',String(value)); freezeControls(value);
    if (!value) { updateButtons(); if (fieldToFocus) { const field = $('#'+fieldToFocus); if (field) { field.setAttribute('aria-invalid','true'); field.setAttribute('aria-describedby','error'); focusField(fieldToFocus); } fieldToFocus = null; } else if (pendingFocus) focusField(pendingFocus); pendingFocus = null; }
  }
  async function api(url, body) {
    const options = {credentials:'same-origin',headers:{}};
    if (body !== undefined) { options.method = 'POST'; options.headers['Content-Type'] = 'application/json'; options.headers['X-CSRF-Token'] = status.csrf_token || ''; options.body = JSON.stringify(body); }
    let response;
    try { response = await fetch(url, options); }
    catch (_) { $('#connection-status').innerHTML = '<span class="dot offline"></span>Disconnected'; throw new Error('The local server could not be reached. Keep the app window open, then reconnect. Your displayed inputs are preserved.'); }
    let data;
    try { data = await response.json(); } catch (_) { throw new Error('The server returned an unreadable response. The action was not confirmed. Reload this migration before retrying.'); }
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
    document.querySelectorAll('.advisor').forEach(panel => {
      const preview = panel.querySelector('[data-field-preview]');
      panel.querySelector('[data-action="adaption-review"]').disabled = pending ||
        ['loading','failed'].includes(preview.dataset.state) || !panel.querySelector('[data-review-consent]').checked;
    });
    $('#city-open').hidden = step === 'inputs' && !draft.files.length;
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
    if ($('#analyze')) {
      const sourceCount = [...document.querySelectorAll('[data-source-content]')].filter(el=>el.value.trim()).length;
      const contracts = [$('#old-spec')?.value,$('#new-spec')?.value].filter(text=>text?.trim() && text.trim() !== '{}').length;
      const ready = Boolean($('#migration-name')?.value.trim() && sourceCount && contracts === 2);
      $('#analyze').disabled = pending || !ready;
      const supplied = contracts + Number(sourceCount > 0);
      $('#ready-progress').value = supplied;
      $('#ready-heading').textContent = supplied + ' of 3 inputs supplied';
      document.querySelectorAll('[data-jump]').forEach(button=>{
        const key=button.dataset.jump;
        const filled = key==='source' ? sourceCount>0 : !['','{}'].includes($('#'+key+'-spec').value.trim());
        button.classList.toggle('supplied',filled);
        button.querySelector('b').textContent = filled ? '✓ Added' : 'Choose';
      });
      $('#input-readiness').textContent = ready ? 'Ready to analyze' : 'Add your contracts and source to continue';
      $('#input-counts').textContent = `${contracts} of 2 contracts · ${sourceCount} source file${sourceCount === 1 ? '' : 's'}`;
      for (const side of ['old','new']) { const text = $('#'+side+'-spec').value; const el = $('#'+side+'-status'); if (el) el.textContent = text.trim() && text.trim() !== '{}' ? (contractNames[side] || 'JSON loaded')+' · '+(new TextEncoder().encode(text).length/1024).toFixed(1)+' KB' : 'No contract added'; }
    }
    navigationState();

  }
  function renderContext() {
    const el = $('#run-context'); el.hidden = !run;
    $('#run-label').textContent = run?.input?.name || run?.name || 'New migration';
    if (!run) return;
    el.innerHTML = `<div><small>MIGRATION</small><strong>${esc(run.input?.name || run.id)}</strong></div><div><small>CONTRACT VERSIONS</small><strong>${esc(run.input?.old_spec?.info?.version || 'Not specified')} → ${esc(run.input?.new_spec?.info?.version || 'Not specified')}</strong></div><div><small>STATE</small><strong>${esc(stageLabel())}</strong></div><div><small>REVIEW REVISION</small><strong>${esc(run.revision)}</strong></div>${dirty ? '<div class="callout warning"><strong>Draft inputs changed.</strong> These results still refer to the saved run. Analyze the revised inputs to create new evidence.</div>' : ''}`;
  }
  function renderHistory() {
    const history = status.runs || [];
    const query = ($('#history-search')?.value || '').trim().toLowerCase();
    const matches = history.filter(item=>(item.name || '').toLowerCase().includes(query));
    $('#history-count').textContent = history.length ? `${history.length} saved migration${history.length === 1 ? '' : 's'}` : 'Saved in this workspace';
    $('#history').innerHTML = matches.length ? matches.slice(0,8).map(item=>`<button class="${run?.id === item.id ? 'selected' : ''}" data-action="open-run" data-id="${esc(item.id)}"><strong>${esc(item.name || item.id)}</strong><small>${esc((item.stage || 'saved').replace(/_/g,' '))} · ${esc(new Date(item.updated_at).toLocaleDateString(undefined,{month:'short',day:'numeric'}))}</small></button>`).join('') : `<p>${query ? 'No matching migrations. Try a different name.' : 'Your saved migrations will appear here.'}</p>`;
  }
  async function refreshStatus() {
    status = await api('/api/status');
    $('#version').textContent = `v${status.version || '1.0'}`;
    $('#connection-status').innerHTML = '<span class="dot"></span>Local server connected';
    $('#mode-label').textContent = status.model?.configured ? 'AI assistance available' : 'Rules-based proposals';
    $('#provider-help').textContent = status.model?.configured
      ? `${status.model.provider || 'Selected provider'} is configured for ${status.model.model || 'the selected model'}. Configuration does not establish successful connectivity. Source is sent only after you select AI assistance and confirm the provider disclosure during proposal preparation.`
      : 'AI assistance is optional. Rules-based proposals work without an account. To enable AI, configure MIGRATION_PROVIDER (gemini or openai), its API key, and optionally MIGRATION_MODEL in the server environment before startup. Never paste keys into project files or this browser.';
    $('#provider-help').textContent += status.adaption?.configured
      ? ' Optional mapping advice is available from '+status.adaption.provider+' on individual findings. Each request needs your consent.'
      : ' For optional Adaption mapping advice, set ADAPTION_API_KEY and ADAPTION_MODEL on the server or configure ADAPTION_LOCAL_MODEL for a locally served checkpoint.';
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
    step = target; clearError(); render(); if (window.scrollY) window.scrollTo({top:0,behavior:'instant'});
    if (announce) { $('#page-title').setAttribute('tabindex','-1'); $('#page-title').focus({preventScroll:true}); }
  }
  function loadDraft(input) { contractNames = {old:null,new:null}; draft = clone(input); oldText = pretty(draft.old_spec); newText = pretty(draft.new_spec); dirty = false; }
  function sourcesHTML() {
    if (!draft.files.length) return `<div class="source-empty">${icon('folder')}<strong>No source files added</strong><p>Choose the Python client and the local modules it imports.</p><span class="tiny">Up to 30 .py files · 256 KB combined</span></div>`;
    return draft.files.map((file,index)=>`<details class="source-editor" id="source-editor-${index}" ${!file.content.trim() ? 'open' : ''}><summary>${icon('code')}<code>${esc(file.path || 'Untitled source')}</code><span class="source-lines">${file.content.split('\n').length} lines</span></summary><div class="editor-body"><div class="source-head"><label class="field"><span>Relative file path</span><input type="text" data-source-path="${index}" value="${esc(file.path)}" aria-label="Source file ${index+1} relative path"></label><button type="button" class="quiet danger" data-action="remove-file" data-index="${index}">Remove file</button></div><label class="field"><span>Python source</span><textarea data-source-content="${index}" spellcheck="false" aria-label="${esc(file.path || 'Python source')}">${esc(file.content)}</textarea></label></div></details>`).join('');
  }
  function contractCard(side,title,description,text) {
    const loaded = text.trim() && text.trim() !== '{}';
    return `<div class="contract-card"><div class="contract-title"><h3>${title}</h3><span class="badge">${side === 'old' ? 'Current' : 'Target'}</span></div><p>${description}</p><label class="field" for="${side}-file"><span>OpenAPI contract · JSON</span><input type="file" id="${side}-file" accept=".json,application/json" aria-label="Load ${side} OpenAPI JSON file"></label><div class="file-status" id="${side}-status">${icon('file')}${loaded ? 'JSON loaded · '+(new TextEncoder().encode(text).length/1024).toFixed(1)+' KB' : 'No contract added'}</div><details class="editor-toggle" id="${side}-json-editor"><summary>View or paste contract JSON</summary><label class="field" for="${side}-spec"><span>${title} JSON</span><textarea id="${side}-spec" spellcheck="false">${esc(text)}</textarea></label></details></div>`;
  }
  function inputView() {
    const examples = [
      ['sample','Request field rename','Follow a small request-key migration.','file'],
      ['response-sample','Nested response change','Review field meaning and unit conversion.','branch'],
      ['custom-example','Custom project checks','Run separate maintained tests in Linux isolation.','shield'],
      ['shared-helper-example','Shared payload helper','Preserve the helper and update one HTTP payload.','code']
    ];
    return `<details class="examples-panel" id="guided-examples"><summary>${icon('help')}Try a guided example<span class="tiny">Four synthetic walkthroughs · optional</span></summary><div class="examples-body"><div class="example-grid">${examples.map(([action,title,description,symbol])=>`<button class="example-choice" data-action="${action}">${icon(symbol)}<span><strong>${title}</strong><small>${description}</small></span></button>`).join('')}</div><details class="detail"><summary>Additional supported and manual-review cases</summary><label class="field" for="example-id"><span>Choose a review example</span><select id="example-id"><option value="local-json-alias">Local payload alias</option><option value="unique-endpoint-method-transport">GET query to POST JSON</option><option value="nested-response-and-unit-change">Nested response and unit change</option><option value="new-required-field-without-value">New required business value</option></select></label><button class="secondary" data-action="load-example">Load review example</button></details></div></details>
      <div class="columns"><div><section class="card"><div class="section-heading"><span class="step-chip">01</span><div><h2>Project details</h2><p>Use a short name to find this run in your history.</p></div></div><label class="field" for="migration-name"><span>Migration name</span><input id="migration-name" type="text" maxlength="100" value="${esc(draft.name)}" placeholder="For example, Billing API v1 to v2" autocomplete="off"></label></section>
      <section class="card"><div class="section-heading"><span class="step-chip">02</span><div><h2>API contracts</h2><p>Compare the API your code uses with the version you want to adopt.</p></div></div><div class="two">${contractCard('old','Current contract','The version your application uses today.',oldText)}${contractCard('new','Replacement contract','The API version you are migrating to.',newText)}</div><p class="inline-note">${icon('file')}OpenAPI 3.0 JSON · up to 512 KB per contract. Contract content is validated during analysis.</p></section>
      <section class="card"><div class="section-heading"><span class="step-chip">03</span><div><h2>Application source</h2><p>Add the Python client and relevant local helper modules.</p></div></div><div class="two source-pickers"><label class="field" for="source-files"><span>Choose Python files</span><input type="file" id="source-files" multiple accept=".py,text/x-python"></label><label class="field"><span>Or choose a folder</span><input id="source-folder" type="file" webkitdirectory multiple></label></div><p class="tiny">Folders include subfolders. Select up to 30 Python files totalling 256 KB. A new selection replaces the current list.</p><div id="source-editors">${sourcesHTML()}</div><div class="upload-caption"><span class="tiny">Use relative paths for nested modules.</span><button class="secondary" data-action="add-file">${icon('plus')}Add source manually</button></div><p class="inline-note">${icon('shield')}Analysis reads a local snapshot. Your application code is not executed during analysis or patch preparation.</p>${run ? '<p class="source-change">Analyzing revised inputs creates a new migration with its own review and approval.</p>' : ''}</section>
      <div class="actionbar"><div><strong id="input-readiness">Add your contracts and source to continue</strong><p class="tiny" id="input-counts"></p></div><button class="primary" id="analyze" data-action="analyze" aria-describedby="input-readiness input-counts">Analyze changes ${icon('arrow')}</button></div></div>
      <aside class="rail"><section class="card"><div class="section-label">INPUT CHECKLIST</div><h3 id="ready-heading">Prepare your files</h3>
        <progress id="ready-progress" max="3" value="0" aria-label="Inputs supplied"></progress>
        <div class="ready-list">${[['old','Current contract'],['new','Replacement contract'],['source','Python source']].map(([key,label])=>`<button data-jump="${key}"><span>${label}</span><b>Choose</b></button>`).join('')}</div>
        <p class="tiny">Select a row to go to that input. Analysis validates the supplied files.</p><div class="rail-note"><h3>Your project stays under your control</h3><p>Inputs are saved by this local workspace. Model assistance is optional and requires separate consent before source is sent to a provider.</p></div></section><section class="card"><h3>Before you start</h3><p>Automatic edits cover a bounded set of Python API patterns. Unsupported changes remain visible for manual review.</p><p>Custom test execution requires WSL2 Ubuntu with Python and bubblewrap on Windows.</p><button class="quiet" data-action="open-help">Read the workspace guide ${icon('arrow')}</button></section></aside></div>`;
  }

  function usageHTML(usages=[]) {
    if (!usages.length) return '<p class="tiny">No supported direct call site was located for this finding. This does not establish that the application is unaffected.</p>';
    return usages.map(u => `<div class="usage"><strong>${esc(u.path || u.file || 'source')}:${esc(u.line || u.lineno || '?')}</strong>${u.code || u.context || u.snippet ? `<pre>${esc(u.code || u.context || u.snippet)}</pre>` : ''}<p>${esc(u.reason || u.description || 'Candidate usage located by source analysis.')}</p></div>`).join('');
  }
  function evidenceHTML(f) {
    return `<details class="detail"><summary>View contract and source evidence</summary><pre>${esc(pretty(f.evidence || {old_field:f.old_field,new_field:f.new_field,operation:f.operation}))}</pre>${usageHTML(f.usages || [])}
      ${status.adaption?.configured ? '' : fieldPreviewHTML(f)}</details>`;
  }
  function fieldPreviewHTML(f) {
    return `<details class="shared-fields" data-field-preview="${esc(f.id)}">
      <summary>Preview shared fields</summary>
      <p class="tiny">${status.adaption?.configured ? 'Local preview. Opening it makes no model request.' : 'No model configured. These fields would be included if you enabled mapping advice.'}</p>
      <div data-preview-content aria-live="polite"></div></details>`;
  }
  function previewSide(label, value) {
    const rows = Array.isArray(value)
      ? value.map(field => `<li><code>${esc(field.path)}</code><small>${esc(field.type)} · ${field.required ? 'Required' : 'Optional'}</small></li>`).join('')
      : value == null ? '' : `<li><code>${esc(value)}</code></li>`;
    return `<section><strong>${label}</strong><ul>${rows || '<li>None</li>'}</ul></section>`;
  }
  async function loadFieldPreview(section) {
    if (!section.open || !section.isConnected || ['loading','ready'].includes(section.dataset.state)) return;
    const output = section.querySelector('[data-preview-content]');
    section.dataset.state = 'loading';
    output.textContent = 'Reading the saved contract…';
    updateButtons();
    try {
      const preview = await api(runURL()+'/adaption-preview', {
        revision:run.revision, finding_id:section.dataset.fieldPreview
      });
      if (!section.isConnected) return;
      const data = preview.metadata;
      output.innerHTML = `<p class="tiny">${esc(data.kind.replaceAll('_',' '))} · ${data.repair_supported ? 'Direct repair supported' : 'Manual decision needed'}</p>
        <div class="preview-sides">${previewSide('Current',data.old)}${previewSide('Replacement',data.new)}</div>
        <details><summary>Exact metadata JSON</summary><pre>${esc(pretty(data))}</pre></details>`;
      section.dataset.prompt = preview.prompt_sha256;
      section.dataset.state = 'ready';
    } catch (error) {
      if (!section.isConnected) return;
      section.dataset.state = 'failed';
      output.textContent = 'Preview unavailable. Reopen to retry.';
      const consent = section.closest('.advisor')?.querySelector('[data-review-consent]');
      if (consent) consent.checked = false;
      fail(error);
    } finally {
      if (section.isConnected) updateButtons();
    }
  }
  document.addEventListener('toggle', event => {
    if (event.target.matches?.('[data-field-preview]')) loadFieldPreview(event.target);
  }, true);
  function advisorHTML(f) {
    const config = status.adaption;
    if (!config?.configured) return '';
    return `<details class="detail advisor"><summary>Get mapping advice · ${esc(config.provider)}</summary>
      <p class="tiny">Model · ${esc(config.model)}. ${config.local ? 'Runs on this computer.' : 'Each review may use credits.'} Source files, endpoint URLs, examples and review notes stay local.</p>
      ${fieldPreviewHTML(f)}
      <label class="selection"><input type="checkbox" data-review-consent><span>Share this change’s field names, JSON paths, types, requirements, HTTP methods and support status with ${esc(config.provider)}.</span></label>
      <button class="secondary" data-action="adaption-review" data-finding="${esc(f.id)}" disabled>Review this change</button>
      <div aria-live="polite" data-review-output></div></details>`;
  }
  async function askAdvisor(button) {
    const panel = button.closest('.advisor');
    const consent = panel.querySelector('[data-review-consent]');
    const output = panel.querySelector('[data-review-output]');
    output.replaceChildren();
    const body = {revision:run.revision, finding_id:button.dataset.finding, review_consent:consent.checked};
    const fingerprint = panel.querySelector('[data-field-preview]').dataset.prompt;
    if (fingerprint) body.prompt_sha256 = fingerprint;
    consent.checked = false;
    const review = await api(runURL()+'/adaption-review', body);
    const advice = review.advice;
    const labels = {review_rename:'Check the rename', review_transport:'Check the HTTP change',
      map_response:'Possible response mapping', manual_review:'Manual review recommended'};
    const mapping = advice.decision === 'map_response';
    output.innerHTML = `<div class="callout"><strong>${esc(labels[advice.decision])}</strong>
      <p>${esc(advice.reason)}</p>
      ${mapping ? `<code>${esc(advice.old_path)} → ${esc(advice.new_path)} · ${esc(advice.transform)}</code>
      <button type="button" class="secondary" data-fill-mapping>Use in draft</button>` : ''}
      <p class="tiny">Model suggestion only. Check the contract before you approve anything.</p></div>`;
    if (mapping) output.querySelector('[data-fill-mapping]').onclick = () => {
      semanticDraft = {run_id:run.id, finding_id:review.finding_id, old_path:advice.old_path,
        new_path:advice.new_path, transform:advice.transform, rationale:''};
      render();
      focusField('semantic-rationale');
      say('Draft filled. Check the fields and units, then explain the business rule in your own words.');
    };
  }
  function findingHTML(f) {
    const supported = Boolean(f.repair_supported), chosen = f.id === selectedFinding;
    return `<article class="finding ${chosen ? 'selected' : ''}"><div class="finding-head"><span class="badge ${supported ? 'pending' : 'review'}">${supported ? 'Candidate available' : f.kind === 'response_changed' ? 'Explicit mapping needed' : 'Manual review'}</span><small class="tiny">${f.usages?.length ? f.usages.length+' located' : 'Review needed'}</small></div><h3>${esc(f.title || (f.kind||'Contract finding').replace(/_/g,' ').replace(/^./,c=>c.toUpperCase()))}</h3><div class="operation">${esc(f.operation || 'API operation')}</div>${f.old_field || f.new_field ? `<div class="mapping"><div><small>OLD FIELD</small><code>${esc(f.old_field || '—')}</code></div><b aria-label="to">→</b><div><small>PROPOSED NEW FIELD</small><code>${esc(f.new_field || '—')}</code></div></div>` : ''}<p>${esc(f.reason || f.description || 'Inspect the contract evidence before deciding what needs to change.')}</p>${supported ? `<label class="selection"><input type="radio" name="finding" value="${esc(f.id)}" ${chosen ? 'checked' : ''}><span>Review this mapping<small>Replacement meaning requires your confirmation.</small></span></label>` : ''}${f.usages?.length ? `<button class="map-link" data-map-id="${esc(f.id)}">${icon('branch')} View ${f.usages.length} call site${f.usages.length===1?'':'s'} on map</button>` : ''}${evidenceHTML(f)}${advisorHTML(f)}</article>`;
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
    return `<div class="columns"><div><section class="card"><div class="section-label">02 / IMPACT</div><h2>Changes and affected code</h2><p>Findings identify supported evidence, not a complete guarantee about your application.</p><div class="stats"><div class="stat"><strong>${all.length}</strong><span>Findings</span></div><div class="stat"><strong>${usageCount}</strong><span>Call sites</span></div><div class="stat"><strong>${repair.length}</strong><span>Supported fixes</span></div></div>${all.length ? all.map(findingHTML).join('') : '<div class="empty"><div class="empty-icon">⌕</div><h3>No finding in supported analysis</h3><p>No supported contract change was found. Dynamic behavior, unsupported schema constructs or indirect client usage may still need manual inspection.</p></div>'}<details class="detail"><summary>Analysis scope and unresolved coverage</summary><pre>${esc(pretty(coverage))}</pre></details></section>${semanticFormHTML()}${repair.length ? `<section class="card"><div class="section-label">YOUR DECISION</div><h2>Confirm the replacement meaning</h2><p>Contract structure alone does not prove equivalent behavior. Confirm the selected field or operation mapping and preserve the intended meaning of its values.</p><label class="selection"><input type="checkbox" id="mapping-confirm"><span>I confirm this selected mapping<small>This allows candidate preparation. It does not approve source edits or test execution.</small></span></label>${status.model?.configured ? `<div class="callout"><strong>Optional AI-assisted proposal</strong><p>${esc(status.model.provider || 'The configured provider')} · ${esc(status.model.model || 'Configured model')}. Configured access does not itself establish a successful model call.</p><label class="selection"><input type="checkbox" id="use-model"><span>Ask AI to review the proposed edits</span></label><div id="model-consent-area" hidden><label class="selection"><input type="checkbox" id="model-consent"><span>I agree to send source excerpts, selected edits, contract context, review comments and retry feedback to ${esc(status.model.provider || 'the configured model provider')}<small>The provider receives code needed for this proposal. Keep secrets and restricted source out of these inputs.</small></span></label><label class="field"><span>AI proposal attempt limit</span><select id="proposal-attempts" aria-label="AI proposal attempt limit"><option value="1">1 attempt · no automatic retry</option><option value="2">Up to 2 attempts · 1 validator-feedback retry</option><option value="3">Up to 3 attempts · 2 validator-feedback retries</option></select><small>Only invalid model outputs are retried. Every accepted candidate still needs your approval. Provider failures stop immediately.</small></label></div></div>` : '<div class="callout neutral"><strong>Deterministic proposal mode</strong><p>The supported rename is built with source analysis and an exact edit. No language model is used in this mode.</p></div>'}<div class="actions"><button class="primary" id="build-candidate" data-action="build" disabled>Prepare candidate patch →</button><button class="secondary" data-action="reject-mapping">Leave mapping unresolved</button></div></section>` : ''}</div><aside class="rail"><section class="card"><div class="section-label">WHAT TO REVIEW</div><h3>Does the meaning match?</h3><p>Check the operation, field types, units and code usage. Confirm a field or response mapping only when its declared meaning and conversion match the legacy contract.</p><p>Each candidate is tied to these input bytes. Revised source needs a new analysis.</p><button class="quiet" data-action="edit-inputs">Review or update inputs →</button></section></aside></div>`;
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
    return `<div class="columns"><div><section class="card"><div class="card-header"><div><div class="section-label">03 / EXACT CANDIDATE</div><h2>Inspect the proposed change</h2><p>Original inputs remain unchanged. This candidate exists separately for your review.</p></div>${badge(run.approved ? 'approved' : 'review_required')}</div><div class="pill-row"><span class="badge">${esc(gen.mode?.replace(/_/g,' ') || 'Deterministic proposal')}</span>${gen.attempts?.length ? `<span class="badge">${gen.attempts.length} model request${gen.attempts.length===1?'':'s'} · ${(gen.attempts.reduce((sum,a)=>sum+Number(a.prompt_bytes||0),0)/1024).toFixed(1)} KB of prompts</span>` : ''}${gen.model ? `<span class="badge">${esc(gen.model)}</span>` : ''}</div><div class="file-list">${changedFiles.map(file => `<span>${esc(file.path)}</span>`).join('')}</div>${c.blast_radius ? `<details class="detail"><summary>Changed files, call sites and spec-linked edits</summary><pre>${esc(pretty({blast_radius:c.blast_radius,edits:c.edits}))}</pre></details>` : ''}<span class="badge">Rule matched · semantic review required</span>${semanticReviewHTML(c)}${diffHTML(c.diff)}<h3>Why this edit?</h3><p>${esc(gen.explanation || c.explanation || c.rationale || 'The selected request sends the old key. This candidate changes that key to the replacement you confirmed and preserves its value.')}</p>${f ? evidenceHTML(f) : ''}${remainingHTML()}<details class="detail"><summary>Candidate identity and source binding</summary><pre>${esc(pretty({candidate_hash:c.candidate_hash,source_hash:c.source_hash,finding_id:c.finding_id}))}</pre></details></section>${customHTML()}<section class="card"><h2>Your review decision</h2><label class="field"><span>Review comment (optional)</span><textarea id="review-comment" maxlength="2000" placeholder="Describe what needs attention. Feedback cannot authorize unsupported changes or weaken validation."></textarea></label><button class="secondary" data-action="comment">Save review comment</button><p class="tiny">Saving a comment clears approval and earlier check results until you review again. Rejecting preserves the diff and comment in history.</p>${run.approved ? `<div class="callout success"><strong>This exact candidate is approved.</strong><p>A changed candidate requires a new review. Test execution remains a separate decision.</p></div><div class="actions"><button class="primary" data-step="verify">Continue to verification →</button><a class="quiet" href="${runURL()}/patch">Download patch</a></div>` : `<label class="selection"><input type="checkbox" id="patch-confirm"><span>I reviewed and approve this exact candidate for verification<small>Approval applies to this candidate and any saved maintained test plan. It does not merge or overwrite your repository.</small></span></label><div class="actions"><button class="primary" id="approve-patch" data-action="approve" disabled>Approve exact patch →</button><button class="secondary danger" data-action="reject-patch">Reject patch</button></div>`}</section></div><aside class="rail"><section class="card"><div class="section-label">AT PROPOSAL TIME</div><h3>Candidate preparation checks</h3>${run.verification ? '<div class="callout"><strong>Behavior checks have since run.</strong><p>The check record below describes proposal time. See Verify for current results.</p><button class="quiet" data-step="verify">View current verification →</button></div>' : ''}${checkHTML(c.checks)}<p class="tiny">This historical record describes checks when the candidate was prepared. Static checks do not execute the application or establish production behavior.</p></section></aside></div>`;
  }
  function customSeed() { return run?.verification_plan ? {files:run.verification_plan.files,timeout_seconds:run.verification_plan.timeout_seconds} : {files:[],timeout_seconds:10}; }
  function customText() { return customDraft?.run_id === run.id ? customDraft.text : pretty(customSeed()); }
  function customMatchesSaved() { return !customDraft || customDraft.run_id !== run?.id || customDraft.text.trim() === pretty(customSeed()).trim(); }
  function customHTML() {
    const saved = run.verification_plan;
    let preview;
    try { const value = JSON.parse(customText()); preview = Array.isArray(value.files) ? value.files : []; } catch (_) { preview = null; }
    const html = `<section class="card"><div class="section-label">MAINTAINED APPLICATION TESTS</div><h2>${saved ? 'Review the saved test plan' : 'Add your verification tests'}</h2><p>Original and candidate use the same separate unittest files. Mock external API behavior; network connections, processes and threads are blocked.</p>
      <label class="field" for="custom-test-files"><span>Choose maintained test files</span><input id="custom-test-files" type="file" accept=".py" multiple><small>1–20 test_*.py files · up to 128 KB combined. Uploading files prepares a draft; save it after review.</small></label>
      ${preview?.length ? preview.slice(0,20).map(file=>`<details class="test-file"><summary><code>${esc(file.path)}</code><span class="tiny">Review source</span></summary><pre>${esc(file.content)}</pre></details>`).join('') : `<div class="test-plan-empty">${preview === null ? 'The draft contains invalid JSON. Open advanced settings to correct it; your text is preserved.' : 'No test files added. Choose your maintained tests or add them in advanced settings.'}</div>`}
      <details class="detail" id="test-plan-editor"><summary>Advanced test plan · source and timeout</summary><p class="tiny">Standard library and bundled HTTPX only. No dependency installation or arbitrary test commands. Each comparison has 384 MB memory, 5 CPU seconds and 32 MB temporary storage; wall timeout may be 2–20 seconds.</p><label class="field" for="custom-tests"><span>Test plan JSON</span><textarea id="custom-tests" spellcheck="false" rows="12">${esc(customText())}</textarea></label></details>
      <label class="selection"><input type="checkbox" id="tests-confirm"><span>I reviewed these tests and the offline execution limits<small>Saving the plan clears previous approval and current results.</small></span></label><button id="save-test-plan" class="secondary" data-action="save-test-plan" disabled>Save reviewed test plan</button>
      ${saved ? `<div class="plan-summary">${icon('file')}<strong>${saved.files.length} saved test file${saved.files.length === 1 ? '' : 's'}</strong><span>· ${saved.timeout_seconds}s per comparison</span><span class="badge">Saved snapshot</span></div><details class="detail"><summary>Test plan identity</summary><code class="plan-identity">${esc(run.verification_plan_hash)}</code></details>` : ''}
      <div class="execution-panel"><h3>Linux isolation</h3><p class="tiny">Custom execution requires a qualified Linux environment. Missing isolation blocks execution and preserves your patch.</p><button class="secondary" data-action="isolation-doctor">Check Linux isolation</button>
      ${isolationStatus ? `<div class="callout success"><strong>Isolation qualification passed</strong><p>${Object.keys(isolationStatus.checks || {}).length} boundary checks passed. The boundary is checked again before every execution.</p><details class="detail"><summary>View qualification evidence</summary><pre>${esc(pretty(isolationStatus))}</pre></details></div>` : '<p class="tiny">On Windows: WSL2 Ubuntu with Python 3 and bubblewrap. No source is uploaded to a cloud execution service.</p>'}
      ${saved && run.approved ? `<label class="selection"><input type="checkbox" id="custom-execute-confirm"><span>Run this approved patch and saved tests in qualified Linux isolation<small>Original and candidate run in separate fresh environments.</small></span></label><button class="primary" id="run-custom" data-action="verify-custom" disabled>Run isolated checks ${icon('arrow')}</button>` : saved ? '<p class="tiny">Approve the patch with this saved test plan before running checks.</p>' : ''}</div></section>`;
    return run.verification_supported ? `<details class="alternative-checks" id="custom-check-option"><summary>Use your own maintained tests instead (optional)</summary>${html}</details>` : html;
  }

  function runURL() { return '/api/runs/' + encodeURIComponent(run.id); }
  function matrixHTML(verification) {
    const rows = verification.matrix || verification.comparisons || [];
    if (!Array.isArray(rows) || !rows.length) return `<pre>${esc(pretty(verification))}</pre>`;
    return `<div class="table-wrap"><table><thead><tr><th>${verification.mode === 'response_examples' ? 'Response example comparison' : 'Client / contract'}</th><th>Result</th><th>Evidence</th></tr></thead><tbody>${rows.map(row => `<tr><td><strong>${esc(row.name || row.label || row.scenario || `${row.client || row.source || ''} / ${row.api || row.contract || ''}`)}</strong></td><td>${badge(row.status ?? (typeof row.passed === 'number' ? (row.failed === 0 ? 'passed' : 'failed') : row.passed ?? row.result))}${typeof (row.total ?? row.tests) === 'number' ? `<p class="tiny">${esc(row.passed)} / ${esc(row.total ?? row.tests)} passed</p>` : ''}</td><td>${row.summary || row.detail || row.error ? esc(row.summary || row.detail || row.error) : `<details><summary>Check details and logs</summary><pre>${esc(pretty(row))}</pre></details>`}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function resultHTML() {
    const v = run.verification;
    if (!v) return '<div class="callout neutral"><strong>Behavior checks have not run.</strong><p>Patch generation and approval are not execution results.</p></div>';
    if (v.mode === 'response_examples') return `<div class="callout ${v.status === 'data_passed' ? 'success' : 'warning'}"><strong>${v.status === 'data_passed' ? 'Mapping examples passed; application code was not executed.' : 'Response examples failed; application code was not executed.'}</strong><p>${esc(v.reason)}</p></div>${matrixHTML(v)}<details class="detail"><summary>Response example check record</summary><pre>${esc(pretty(v))}</pre></details>`;
    if (v.mode === 'isolated_custom_unittest') return `<div class="callout ${v.status === 'passed' ? 'success' : 'warning'}"><strong>${v.status === 'passed' ? 'Candidate passed supplied isolated checks.' : 'Custom checks failed or did not complete.'}</strong><p>${esc(v.scope)}</p><p>${v.regression_demonstrated ? 'The original failed a check linked to the migration. The candidate passed the same tests.' : 'A migration regression was not demonstrated by these comparisons. Review test coverage.'}</p></div>${matrixHTML(v)}<details><summary>Isolation, limits and complete execution evidence</summary><pre>${esc(pretty(v))}</pre></details>`;
    const passed = v.status === 'passed';
    return `<div class="callout ${passed ? 'success' : 'warning'}"><strong>${passed ? 'Candidate passed the declared fixture checks.' : v.status === 'unsupported' ? 'Verification is unavailable for this input.' : 'Inspect the verification outcome.'}</strong><p>${esc(v.summary || v.reason || 'These results describe the declared local fixture and checks. They do not establish behavior outside that scope.')}</p></div>${matrixHTML(v)}<details class="detail"><summary>Execution logs and full verification record</summary><pre>${esc(pretty(v))}</pre></details>`;
  }
  function verifyView() {
    const registered = run.verification_supported;
    const result = `<section class="card"><div class="section-label">VERIFICATION RESULTS</div><div class="outcome-header"><h2>Compare the behavior</h2>${badge(run.verification?.status || 'not_run')}</div><p>Results apply to the approved candidate and the checks shown below.</p>${resultHTML()}${remainingHTML()}</section>`;
    const approval = !run.approved ? '<section class="card"><h2>Approval is required</h2><p>Review and approve the exact patch before running checks.</p><button class="primary" data-step="review">Return to review →</button></section>' : '';
    const fixture = registered && run.approved ? `<section class="card"><div class="section-label">REGISTERED FIXTURE</div><h2>Run the included behavior checks</h2><p>This first-party fixture compares original and candidate against the declared old and new API behavior.</p><label class="selection"><input type="checkbox" id="execution-confirm"><span>Run the registered fixture checks for this approved candidate<small>These fixture results cover the declared sample behavior.</small></span></label><button class="primary" id="run-verification" data-action="verify" disabled>${run.verification ? 'Run fixture checks again' : 'Run fixture checks'} ${icon('arrow')}</button></section>` : '';
    return `<div class="columns"><div>${approval}${result}${fixture}${customHTML()}${run.candidate.semantic_mapping && run.approved ? `<details class="alternative-checks" id="response-data-checks"><summary>Check JSON response examples without executing code</summary>${responseExamplesHTML()}</details>` : ''}<div class="actionbar"><button class="secondary" data-step="review">← Review patch</button><button class="primary" data-step="handoff">Continue to export ${icon('arrow')}</button></div></div><aside class="rail"><section class="card"><div class="section-label">READ THE RESULT</div><h3>What a passing check means</h3><p>Only the supplied assertions and declared behavior are covered.</p><ul class="checklist"><li>Original failing and candidate passing demonstrates the regression asserted by those tests.</li><li>Both passing means that regression was not demonstrated.</li><li>Empty, skipped, failed or interrupted candidate checks cannot pass.</li></ul><div class="rail-note"><p>For custom checks, every changed application file must be observed executing. This is not complete branch coverage.</p></div></section></aside></div>`;
  }

  function handoffView() {
    const artifacts = [
      ['patch','Migration patch','Unified diff for review and application in your checkout.','code'],
      ['export','Review evidence · JSON','Inputs, exact candidate, approval and recorded check results.','file'],
      ['trace','Activity log · JSONL','Analysis, review decisions and verification history.','clock']
    ];
    if (run.verification?.mode === 'registered_response_behavior') artifacts.push(['junit','Comparison checks · JUnit','Includes the expected original/new failure comparison.','file']);
    return `<div class="columns"><div><section class="card"><div class="section-label">REVIEW PACKAGE</div><div class="outcome-header"><h2>Your migration is ready for review</h2>${badge(run.approved ? 'approved' : 'not_approved')}</div><p>Download the exact patch and evidence. Your source repository has not been modified.</p>${resultHTML()}${remainingHTML()}<div class="downloads">${artifacts.map(([route,title,description,symbol])=>`<a href="${runURL()}/${route}">${icon(symbol)}<span>${title}<small>${description}</small></span><span class="download-arrow" aria-hidden="true">↓</span></a>`).join('')}</div><p class="inline-note">${icon('shield')}Review evidence includes source code and contracts. Treat downloaded files as private project data.</p></section><div class="actions"><button class="secondary" data-step="verify">← Inspect checks</button><button class="secondary" data-action="new">Create another migration</button></div></div><aside class="rail"><section class="card"><div class="section-label">NEXT STEPS</div><h3>Use your normal release process</h3><ol class="task-list"><li><span class="number">1</span><span><strong>Review the scope</strong><small>Resolve findings not covered by this patch.</small></span></li><li><span class="number">2</span><span><strong>Apply in a working branch</strong><small>Inspect the diff and run your broader application tests.</small></span></li><li><span class="number">3</span><span><strong>Coordinate release</strong><small>Follow your code-review and rollout process.</small></span></li></ol><div class="rail-note"><p>Passing checks do not establish production readiness. No commit, merge or deployment is created here.</p></div></section></aside></div>`;
  }

  function activityHTML() {
    if (!run) return '';
    const comments = run.review_feedback || [];
    const failures = run.generation_failures || [];
    return `<section class="card activity"><details><summary>Activity & decisions · ${(run.events || []).length} events</summary>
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
    const openSections = new Set([...document.querySelectorAll('#view details[id][open]')].map(el=>el.id));
    $('#view').innerHTML = ({inputs:inputView,impact:impactView,review:reviewView,verify:verifyView,handoff:handoffView})[step]() + activityHTML();
    document.querySelectorAll('#view details[id]').forEach(el=>{if (openSections.has(el.id)) el.open=true;});
    updateButtons(); if (pending) freezeControls(true);
    renderHistory();
  }
  $('#city-open').onclick = () => showExplorer();
  async function showExplorer(findingId) {
    const opener = $('#city-open');
    if (opener.disabled) return;
    opener.disabled = true;
    opener.textContent = 'Loading map…';
    try {
      syncInputs();
      const active = step === 'inputs' ? null : run;
      const files = clone(active ? active.input.files : draft.files);
      if (!files.length) return say('Add Python files or load an example to explore.');
      const city = await import('/city.js');
      const tests = active?.verification_plan?.files || [];
      await city.openCity(files, active, api, esc, tests, findingId);
    } catch (err) { fail(err); }
    finally { opener.disabled = false; opener.textContent = 'Explore codebase'; }
  }
  function syncInputs() {
    if (step !== 'inputs') return;
    draft.name = $('#migration-name').value; oldText = $('#old-spec').value; newText = $('#new-spec').value;
    document.querySelectorAll('[data-source-path]').forEach(el => { draft.files[Number(el.dataset.sourcePath)].path = el.value; });
    document.querySelectorAll('[data-source-content]').forEach(el => { draft.files[Number(el.dataset.sourceContent)].content = el.value; });
  }
  function parseInput() {
    syncInputs();
    if (!draft.name.trim()) throw new Error('Give this migration a name so you can identify it in history.');
    if (!draft.files.length || draft.files.some(file => !file.path.trim() || !file.content.trim())) throw new Error('Provide a relative Python file path and source content for each file, or remove empty files.');
    // JSON.parse would silently discard duplicate keys before the server could detect them.
    return {name:draft.name, files:draft.files, old_spec_json:oldText, new_spec_json:newText};
  }
  async function acceptRun(value,target) { run = value.run || value; semanticDraft = null; customDraft = null; loadDraft(run.input || draft); selection(); navigate(target); await refreshStatus(); }
  async function action(name,target) {
    switch (name) {
      case 'adaption-review': return perform('Reviewing contract metadata…', () => askAdvisor(target));
      case 'open-help': $('#help-dialog').showModal(); return;
      case 'close-help': $('#help-dialog').close(); return;
      case 'shared-helper-example': return perform('Loading the shared invoice helper project…',async () => { parkEditedInputs(); const value = await api('/api/shared-helper-example'); run = null; selectedFinding = null; loadDraft(value.input); customDraft = {run_id:null,text:pretty(value.plan)}; step = 'inputs'; render(); say('Existing synthetic invoice project loaded with its original test and three added new-contract behavior tests. Analyze and review the customer_name → customer_display_name mapping. Only the HTTP call site is expanded; the shared helper stays unchanged.'); });
      case 'custom-example': return perform('Loading a custom project and separate maintained tests…',async () => { parkEditedInputs(); const value = await api('/api/custom-example'); run = null; selectedFinding = null; loadDraft(value.input); customDraft = {run_id:null,text:pretty(value.plan)}; step = 'inputs'; render(); say('Custom billing project loaded. Analyze, explicitly map /total to /billing/amount_cents with division by 100, then prepare a patch. Separate maintained tests will be available in Review.'); });
      case 'save-test-plan': return perform('Validating and saving maintained tests…',async () => { const text = $('#custom-tests').value; customDraft = {run_id:run.id,text}; const value = await api(runURL()+'/verification-plan',{revision:run.revision,plan_json:text,tests_reviewed:$('#tests-confirm').checked}); await acceptRun(value,'review'); say('Test plan saved. Review and approve the exact patch with this plan. Previous approval and current results were cleared.'); });
      case 'isolation-doctor': return perform('Checking the Linux isolation boundary…',async () => { isolationStatus = null; const value = await api('/api/isolation/doctor',{}); isolationStatus = value; render(); say('Isolation boundary checks passed. Each custom execution requalifies independently.'); });
      case 'verify-custom': return perform('Running original and candidate in separate isolated environments…',async () => { const value = await api(runURL()+'/verify-custom',{revision:run.revision,verification_plan_hash:run.verification_plan_hash,execute_confirmed:$('#custom-execute-confirm').checked}); await acceptRun(value,'verify'); say('Isolated custom checks finished. Inspect both comparisons, logs and the declared test coverage.'); });
      case 'response-sample': return perform('Loading the registered response migration…',async () => { parkEditedInputs(); const value = await api('/api/response-sample'); run = null; semanticDraft = null; examplesDraft = null; selectedFinding = null; loadDraft(value); step = 'inputs'; render(); say('Registered two-file invoice example loaded. Analyze, choose an explicit response mapping and review its patch before verification.'); });
      case 'save-semantic': return perform('Validating and saving the explicit semantic decision…',async () => { const tests = customDraft?.run_id === run.id ? customDraft.text : null; const mapping = semanticValue(); const result = await api(runURL()+'/map-response',{revision:run.revision,finding_id:mapping.finding_id,mapping,semantics_confirmed:$('#semantic-confirm').checked}); await acceptRun(result,'impact'); if (tests) customDraft = {run_id:run.id,text:tests}; say('Mapping saved. Any prior patch, approval and current verification were cleared. Prepare and review a new exact response patch.'); });
      case 'build-response': return perform('Preparing the explicit response patch…',async () => { if (!semanticMatchesSaved()) throw new Error('Save your mapping changes before preparing a patch.'); const tests = customDraft?.run_id === run.id ? customDraft.text : null; const result = await api(runURL()+'/candidate',{revision:run.revision,finding_id:run.semantic_mapping.finding_id,mapping_confirmed:true}); selectedFinding = run.semantic_mapping.finding_id; await acceptRun(result,'review'); if (tests) { customDraft = {run_id:run.id,text:tests}; render(); } });
      case 'load-response-cases': return perform('Loading synthetic paired response examples…',async () => { examplesDraft = {run_id:run.id,text:pretty(await api('/api/response-example-cases'))}; render(); focusField('response-examples'); say('Synthetic invoice examples loaded. Review or replace the responses and expected legacy values before checking.'); });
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
      case 'new': parkEditedInputs(); run = null; selectedFinding = null; draft = {name:'My API migration',old_spec:{},new_spec:{},files:[]}; oldText = '{}'; newText = '{}'; dirty = false; navigate('inputs'); say('New migration started. Saved migrations remain available in history.' + (parkedDraft ? ' Earlier edited inputs can be restored from Scope & help.' : '')); return;
    }
  }
  document.addEventListener('input', event => {
    if (event.target.id === 'history-search') { renderHistory(); return; }
    if (event.target.hasAttribute('data-source-path')) { const summary = event.target.closest('.source-editor')?.querySelector('summary code'); if (summary) summary.textContent = event.target.value || 'Untitled source'; }
    if (event.target.hasAttribute('data-source-content')) { const count = event.target.closest('.source-editor')?.querySelector('.source-lines'); if (count) count.textContent = event.target.value.split('\n').length+' lines'; }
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
    const button = event.target.closest('button'); if (!button) return;
    if (button.dataset.action === 'close-help') { $('#help-dialog').close(); return; }
    if (pending) return;
    if (button.dataset.jump) {
      const key=button.dataset.jump;
      const field=$(key==='source'?'#source-files':'#'+key+'-file');
      field.scrollIntoView({block:'center'}); field.focus({preventScroll:true}); return;
    }
    if (button.dataset.mapId) return showExplorer(button.dataset.mapId);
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
    if (['old-file','new-file','source-files','source-folder'].includes(el.id)) perform('Reading selected files locally…',async () => {
      syncInputs();
      if (el.id === 'source-files' || el.id === 'source-folder') {
        const folder = el.id === 'source-folder';
        const sourcePath = file => folder ? file.webkitRelativePath.split('/').slice(1).join('/') : file.name;
        const selected = [...el.files].filter(file => !folder || file.name.endsWith('.py'));
        if (folder && !selected.length) throw new Error('No Python files found.');
        if (!selected.length) return;
        if (selected.length > 30 || selected.reduce((n,file) => n + file.size,0) > 256000) throw new Error('Choose at most 30 Python files totaling no more than 256 KB. The previous source list is preserved.');
        const names = selected.map(file => sourcePath(file).toLowerCase());
        if (new Set(names).size !== names.length) throw new Error('Selected source files have duplicate names. Load distinct files or paste them with unique relative paths. The previous source list is preserved.');
        if (selected.some(file => !file.name.endsWith('.py'))) throw new Error('Choose Python .py source files. The previous source list is preserved.');
        const files = await Promise.all(selected.map(async file => ({path:sourcePath(file),content:await file.text()}))); draft.files = files;
      } else if (el.files[0]) {
        if (el.files[0].size > 1000000) throw new Error('Choose a JSON contract smaller than 1 MB. The previous contract is preserved.');
        const text = await el.files[0].text(); try { JSON.parse(text); } catch (error) { throw new Error(`${el.id === 'old-file' ? 'Old' : 'New'} contract file is not valid JSON: ${error.message}. The previous contract is preserved.`); } if (el.id === 'old-file') { oldText = text; contractNames.old = el.files[0].name; } else { newText = text; contractNames.new = el.files[0].name; }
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
