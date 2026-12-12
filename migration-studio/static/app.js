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
    verify:['Check the behavior','Run the registered fixture and inspect what the results actually establish.'],
    handoff:['Take the evidence into review','Download the patch and an honest record of its scope and verification.']
  };
  let status = {}, run = null, step = 'inputs', selectedFinding = null, pending = false;
  let draft = {name:'My API migration',old_spec:{},new_spec:{},files:[{path:'client.py',content:''}]};
  let oldText = '{}', newText = '{}';
  let dirty = false;
  let parkedDraft = null;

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
    if (approve) approve.disabled = pending || !$('#patch-confirm')?.checked;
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
    return `<div class="columns"><div><section class="card"><div class="card-header"><div><div class="section-label">01 / DEFINE YOUR TASK</div><h2>Choose a migration</h2><p>Start with a complete runnable sample, or provide your own contracts and Python files for read-only analysis and candidate review.</p></div></div><button class="primary" data-action="sample">Load registered sample</button><details class="detail"><summary>Explore additional migration cases</summary><label class="field"><span>Review-only example</span><select id="example-id"><option value="local-json-alias">Local payload alias · patch review</option><option value="unique-endpoint-method-transport">GET query → POST JSON · patch review</option><option value="nested-response-and-unit-change">Nested response / unit change · manual review</option><option value="new-required-field-without-value">New required business value · manual review</option></select></label><button class="secondary" data-action="load-example">Load review example</button><p class="tiny">These synthetic cases can be analyzed and exported. Automatic execution remains limited to the registered sample.</p></details><p class="tiny">Sample: one HTTPX request-body key changes from <code>user_id</code> to <code>customer_id</code>. Verification executes this registered fixture only.</p><label class="field"><span>Migration name</span><input id="migration-name" type="text" maxlength="120" value="${esc(draft.name)}" placeholder="Billing API v1 to v2"></label><div class="two"><label class="field"><span>Old OpenAPI contract · JSON</span><small>The version currently used by your client.</small><input type="file" id="old-file" accept=".json,application/json" aria-label="Load old OpenAPI JSON file"><textarea id="old-spec" spellcheck="false">${esc(oldText)}</textarea></label><label class="field"><span>New OpenAPI contract · JSON</span><small>The version you want to adopt.</small><input type="file" id="new-file" accept=".json,application/json" aria-label="Load new OpenAPI JSON file"><textarea id="new-spec" spellcheck="false">${esc(newText)}</textarea></label></div><h3>Python source files</h3><p>Paste source or load <code>.py</code> files. Source is analyzed, never executed during analysis or patch generation.</p><label class="field"><span>Replace source list with Python files</span><input type="file" id="source-files" multiple accept=".py,text/x-python"></label><div id="source-editors">${sourcesHTML()}</div><button class="secondary" data-action="add-file">＋ Add Python file</button><div class="callout neutral"><strong>Data boundary</strong><p>Inputs are stored by the local server for this workspace. Source is sent to an external model only if you separately select the AI option and confirm it when preparing a candidate.</p></div>${run ? '<p class="source-change">Editing inputs creates a new analysis. Existing approvals and test results remain attached to their original saved run.</p>' : ''}<div class="actions end"><span class="tiny">JSON OpenAPI 3.0 contracts and Python source.</span><button class="primary" id="analyze" data-action="analyze">Analyze inputs →</button></div></section></div><aside class="rail"><section class="card"><div class="section-label">TASK FIT</div><h3>Know the supported scope</h3><ul class="checklist"><li>Compare old and new contract evidence.</li><li>Locate supported direct HTTP calls with literal payloads.</li><li>Review a proposed request-key rename.</li><li>Verify the exact registered sample using actual local execution.</li></ul><div class="callout warning"><strong>Custom project verification</strong><p>Custom source can be analyzed and reviewed. This release does not execute arbitrary uploaded projects or their test commands.</p></div><p class="tiny">Endpoint moves, response nesting and dynamic wrappers may require manual work. Unsupported or unresolved findings stay visible.</p></section></aside></div>`;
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
    return `<article class="finding ${chosen ? 'selected' : ''}"><div class="finding-head"><span class="badge ${supported ? 'pending' : 'review'}">${supported ? 'Candidate available' : 'Manual review'}</span><small class="tiny">${esc(f.kind || 'Contract change')}</small></div><h3>${esc(f.title || f.kind?.replace(/_/g,' ') || 'Contract finding')}</h3><div class="operation">${esc(f.operation || 'API operation')}</div>${f.old_field || f.new_field ? `<div class="mapping"><div><small>OLD FIELD</small><code>${esc(f.old_field || '—')}</code></div><b aria-label="to">→</b><div><small>PROPOSED NEW FIELD</small><code>${esc(f.new_field || '—')}</code></div></div>` : ''}<p>${esc(f.reason || f.description || 'Inspect the contract evidence before deciding what needs to change.')}</p>${supported ? `<label class="selection"><input type="radio" name="finding" value="${esc(f.id)}" ${chosen ? 'checked' : ''}><span>Review this mapping<small>Replacement meaning requires your confirmation.</small></span></label>` : ''}${evidenceHTML(f)}</article>`;
  }
  function impactView() {
    const all = findings(), repair = all.filter(f => f.repair_supported), usageCount = all.reduce((n,f) => n + (f.usages?.length || 0),0);
    const coverage = run.analysis?.coverage || [];
    return `<div class="columns"><div><section class="card"><div class="section-label">02 / IMPACT</div><h2>Contract differences with code context</h2><p>Findings identify supported evidence, not a complete guarantee about your application.</p><div class="stats"><div class="stat"><strong>${all.length}</strong><span>Contract findings</span></div><div class="stat"><strong>${usageCount}</strong><span>Candidate usages</span></div><div class="stat"><strong>${repair.length}</strong><span>Supported proposals</span></div></div>${all.length ? all.map(findingHTML).join('') : '<div class="empty"><div class="empty-icon">⌕</div><h3>No finding in supported analysis</h3><p>No supported contract change was found. Dynamic behavior, unsupported schema constructs or indirect client usage may still need manual inspection.</p></div>'}<details class="detail"><summary>Analysis scope and unresolved coverage</summary><pre>${esc(pretty(coverage))}</pre></details></section>${repair.length ? `<section class="card"><div class="section-label">YOUR DECISION</div><h2>Confirm the replacement meaning</h2><p>Contract structure alone does not prove equivalent behavior. Confirm the selected field or operation mapping and preserve the intended meaning of its values.</p><label class="selection"><input type="checkbox" id="mapping-confirm"><span>I confirm this selected mapping<small>This allows candidate preparation. It does not approve source edits or test execution.</small></span></label>${status.model?.configured ? `<div class="callout"><strong>Optional AI-assisted proposal</strong><p>${esc(status.model.provider || 'The configured provider')} · ${esc(status.model.model || 'Configured model')}. Configured access does not itself establish a successful model call.</p><label class="selection"><input type="checkbox" id="use-model"><span>Use AI to propose this supported edit</span></label><div id="model-consent-area" hidden><label class="selection"><input type="checkbox" id="model-consent"><span>I agree to send selected source, contract context, review comments and retry feedback to ${esc(status.model.provider || 'the configured model provider')}<small>The provider receives code needed for this proposal. Keep secrets and restricted source out of these inputs.</small></span></label><label class="field"><span>AI proposal attempt limit</span><select id="proposal-attempts" aria-label="AI proposal attempt limit"><option value="1">1 attempt · no automatic retry</option><option value="2">Up to 2 attempts · 1 validator-feedback retry</option><option value="3">Up to 3 attempts · 2 validator-feedback retries</option></select><small>Only invalid model outputs are retried. Every accepted candidate still needs your approval. Provider failures stop immediately.</small></label></div></div>` : '<div class="callout neutral"><strong>Deterministic proposal mode</strong><p>The supported rename is built with source analysis and an exact edit. No language model is used in this mode.</p></div>'}<div class="actions"><button class="primary" id="build-candidate" data-action="build" disabled>Prepare candidate patch →</button><button class="secondary" data-action="reject-mapping">Leave mapping unresolved</button></div></section>` : ''}</div><aside class="rail"><section class="card"><div class="section-label">WHAT TO REVIEW</div><h3>Does the meaning match?</h3><p>Check the operation, field types and code usage. Confirm a mapping only when the new key should carry the same value.</p><p>Each candidate is tied to these input bytes. Revised source needs a new analysis.</p><button class="quiet" data-action="edit-inputs">Review or update inputs →</button></section></aside></div>`;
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
    return `<div class="columns"><div><section class="card"><div class="card-header"><div><div class="section-label">03 / EXACT CANDIDATE</div><h2>Inspect the proposed change</h2><p>Original inputs remain unchanged. This candidate exists separately for your review.</p></div>${badge(run.approved ? 'approved' : 'review_required')}</div><div class="pill-row"><span class="badge">${esc(gen.mode?.replace(/_/g,' ') || 'Deterministic proposal')}</span>${gen.model ? `<span class="badge">${esc(gen.model)}</span>` : ''}</div><div class="file-list">${changedFiles.map(file => `<span>${esc(file.path)}</span>`).join('')}</div>${c.blast_radius ? `<details class="detail"><summary>Changed files, call sites and spec-linked edits</summary><pre>${esc(pretty({blast_radius:c.blast_radius,edits:c.edits}))}</pre></details>` : ''}<span class="badge">Rule matched · semantic review required</span>${diffHTML(c.diff)}<h3>Why this edit?</h3><p>${esc(gen.explanation || c.explanation || c.rationale || 'The selected request sends the old key. This candidate changes that key to the replacement you confirmed and preserves its value.')}</p>${f ? evidenceHTML(f) : ''}${remainingHTML()}<details class="detail"><summary>Candidate identity and source binding</summary><pre>${esc(pretty({candidate_hash:c.candidate_hash,source_hash:c.source_hash,finding_id:c.finding_id}))}</pre></details></section><section class="card"><h2>Your review decision</h2><label class="field"><span>Review comment (optional)</span><textarea id="review-comment" maxlength="2000" placeholder="Describe what needs attention. Feedback cannot authorize unsupported changes or weaken validation."></textarea></label><button class="secondary" data-action="comment">Save review comment</button><p class="tiny">Saving a comment clears approval and earlier check results until you review again. Rejecting preserves the diff and comment in history.</p>${run.approved ? `<div class="callout success"><strong>This exact candidate is approved.</strong><p>A changed candidate requires a new review. Test execution remains a separate decision.</p></div><div class="actions"><button class="primary" data-step="verify">Continue to verification →</button><a class="quiet" href="${runURL()}/patch">Download patch</a></div>` : `<label class="selection"><input type="checkbox" id="patch-confirm"><span>I reviewed and approve this exact candidate for verification<small>Approval applies to the displayed candidate identity. It does not merge or overwrite your repository.</small></span></label><div class="actions"><button class="primary" id="approve-patch" data-action="approve" disabled>Approve exact patch →</button><button class="secondary danger" data-action="reject-patch">Reject patch</button></div>`}</section></div><aside class="rail"><section class="card"><div class="section-label">AT PROPOSAL TIME</div><h3>Candidate preparation checks</h3>${run.verification ? '<div class="callout"><strong>Behavior checks have since run.</strong><p>The check record below describes proposal time. See Verify for current results.</p><button class="quiet" data-step="verify">View current verification →</button></div>' : ''}${checkHTML(c.checks)}<p class="tiny">This historical record describes checks when the candidate was prepared. Static checks do not execute the application or establish production behavior.</p></section></aside></div>`;
  }
  function runURL() { return '/api/runs/' + encodeURIComponent(run.id); }
  function matrixHTML(verification) {
    const rows = verification.matrix || verification.comparisons || [];
    if (!Array.isArray(rows) || !rows.length) return `<pre>${esc(pretty(verification))}</pre>`;
    return `<div class="table-wrap"><table><thead><tr><th>Client / contract</th><th>Result</th><th>Evidence</th></tr></thead><tbody>${rows.map(row => `<tr><td><strong>${esc(row.name || row.label || row.scenario || `${row.client || row.source || ''} / ${row.api || row.contract || ''}`)}</strong></td><td>${badge(row.status ?? (typeof row.passed === 'number' ? (row.failed === 0 ? 'passed' : 'failed') : row.passed ?? row.result))}${typeof row.total === 'number' ? `<p class="tiny">${esc(row.passed)} / ${esc(row.total)} passed</p>` : ''}</td><td>${row.summary || row.detail ? esc(row.summary || row.detail) : `<details><summary>Check details and logs</summary><pre>${esc(pretty(row))}</pre></details>`}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function resultHTML() {
    const v = run.verification;
    if (!v) return '<div class="callout neutral"><strong>Behavior checks have not run.</strong><p>Patch generation and approval are not execution results.</p></div>';
    const passed = v.status === 'passed';
    return `<div class="callout ${passed ? 'success' : 'warning'}"><strong>${passed ? 'Candidate passed the declared fixture checks.' : v.status === 'unsupported' ? 'Verification is unavailable for this input.' : 'Inspect the verification outcome.'}</strong><p>${esc(v.summary || v.reason || 'These results describe the declared local fixture and checks. They do not establish behavior outside that scope.')}</p></div>${matrixHTML(v)}<details class="detail"><summary>Execution logs and full verification record</summary><pre>${esc(pretty(v))}</pre></details>`;
  }
  function verifyView() {
    return `<div class="columns"><div><section class="card"><div class="section-label">04 / BEHAVIOR CHECKS</div><h2>Verify the approved candidate</h2><p>Verification compares the original and candidate against registered old/new API behavior using independent checks.</p>${!run.approved ? '<div class="callout warning"><strong>Approval needed</strong><p>Review and approve the exact patch before running any consumer code.</p></div><button class="primary" data-step="review">Review candidate →</button>' : ''}<div class="callout neutral"><strong>Execution scope</strong><p>This release executes only the registered sample client against a local HTTP contract fixture. It does not run arbitrary imported source or customer-supplied test commands.</p></div>${run.verification_supported === false ? `<div class="callout warning"><strong>Custom verification is not supported</strong><p>${esc(run.verification_reason || 'You can export the candidate and evidence for testing in your own reviewed development environment.')}</p></div>` : ''}${resultHTML()}${run.approved && run.verification_supported !== false ? `<label class="selection"><input type="checkbox" id="execution-confirm"><span>Run the registered fixture checks for this approved candidate<small>Execute the reviewed sample client locally against the old and new fixture APIs. Verification tests remain independent of the proposed patch.</small></span></label><div class="actions"><button class="primary" id="run-verification" data-action="verify" disabled>${run.verification ? 'Run checks again' : 'Run verification'}</button></div>` : ''}${remainingHTML()}<div class="actions"><button class="secondary" data-step="review">← Review patch</button><button class="primary" data-step="handoff">Prepare handoff →</button></div></section></div><aside class="rail"><section class="card"><h3>Read each result in context</h3><ul class="checklist"><li>Original / old should establish the fixture baseline.</li><li>Original / new should reproduce the migration break.</li><li>Candidate / new should restore the declared behavior.</li><li>Skipped, failed or unsupported checks remain visible.</li></ul><p class="tiny">A finished job may report a failure. Production rollout, webhooks and real data are not checked by this fixture.</p></section></aside></div>`;
  }
  function handoffView() {
    return `<div class="columns"><div><section class="card"><div class="section-label">05 / REVIEW HANDOFF</div><h2>Bring the evidence to your reviewer</h2><p>Download a candidate patch and the recorded inputs, decisions and checks. No commit, pull request, merge or production deployment is created.</p><div class="pill-row">${badge(run.approved ? 'approved' : 'not_approved')}${badge(run.verification?.status || 'not_run')}</div>${resultHTML()}${remainingHTML()}<div class="downloads"><a href="${runURL()}/trace"><span>Download activity trace · JSONL<small>Analysis, proposal attempts, review decisions and checks. Corruption detection only; no authenticated identity.</small></span><span aria-hidden="true">↓</span></a><a href="${runURL()}/patch"><span>Download candidate patch<small>Unified diff for review and application in your own environment.</small></span><span aria-hidden="true">↓</span></a><a href="${runURL()}/export"><span>Download review evidence · JSON<small>Includes source, contracts, candidate and actual status. Treat it as private project data.</small></span><span aria-hidden="true">↓</span></a></div><div class="callout warning"><strong>Next: your normal review and release process</strong><p>Review unresolved findings, run the relevant application tests in your environment, and coordinate rollout. This workspace has not changed your source repository.</p></div><div class="actions"><button class="secondary" data-step="verify">← Inspect checks</button><button class="primary" data-action="new">Start another migration</button></div></section></div><aside class="rail"><section class="card"><h3>Review package checklist</h3><ul class="checklist"><li>Old and new contracts</li><li>Original source snapshot</li><li>Selected mapping and exact diff</li><li>Candidate approval state</li><li>Actual checks or explicit not-run status</li><li>Remaining support limitations</li></ul></section></aside></div>`;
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
    const [title,description] = headings[step]; $('#page-title').textContent = title; $('#page-description').textContent = description;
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
  async function acceptRun(value,target) { run = value.run || value; loadDraft(run.input || draft); selection(); navigate(target); await refreshStatus(); }
  async function action(name,target) {
    switch (name) {
      case 'sample': return perform('Loading registered sample…',async () => { parkEditedInputs(); const input = await api('/api/sample'); run = null; selectedFinding = null; loadDraft(input.input || input); step = 'inputs'; render(); say('Registered sample loaded. Inspect the contracts and source, then choose Analyze inputs.' + (parkedDraft ? ' Your earlier edited inputs can be restored from Scope & help.' : '')); });
      case 'load-example': return perform('Loading review-only migration example…',async () => { const value = await api('/api/examples/'+encodeURIComponent($('#example-id').value)); parkEditedInputs(); run = null; selectedFinding = null; loadDraft(value); step = 'inputs'; render(); say('Review-only example loaded. Analyze it to inspect supported edits or manual-review findings. This example will not execute on the host.'); });
      case 'analyze': return perform('Comparing contracts and locating Python usage…',async () => { const input = parseInput(); const result = await api('/api/analyze',{input}); await acceptRun(result,'impact'); });
      case 'build': return perform($('#use-model')?.checked ? 'Requesting and validating the AI proposal…' : 'Preparing and validating the candidate…',async () => { const useModel = Boolean($('#use-model')?.checked); const consent = Boolean($('#model-consent')?.checked); const result = await api(runURL()+'/candidate',{revision:run.revision,finding_id:selectedFinding,mapping_confirmed:$('#mapping-confirm').checked,use_model:useModel,model_consent:consent,proposal_attempts:Number($('#proposal-attempts')?.value || 1)}); await acceptRun(result,'review'); });
      case 'approve': return perform('Recording approval of this exact candidate…',async () => { const result = await api(runURL()+'/approve',{revision:run.revision,candidate_hash:run.candidate.candidate_hash,reviewed:$('#patch-confirm').checked}); await acceptRun(result,'verify'); });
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
