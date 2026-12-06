"use strict";

const $ = (id) => document.getElementById(id);
const busyStages = new Set(["analyzing", "building", "verifying"]);
const state = { meta: null, runs: [], run: null, selected: null, pending: false, mapping: null, usage: null, refreshing: false, refreshAgain: false };
const fragment = new URLSearchParams(location.hash.slice(1));
if (fragment.has("token")) {
  sessionStorage.setItem("migration-session", fragment.get("token"));
  history.replaceState(null, "", location.pathname);
}
const token = sessionStorage.getItem("migration-session") || "";

function showError(message) {
  $("error").textContent = message || "";
  $("error").hidden = !message;
}

async function request(path, body, binary = false) {
  const options = { headers: { Authorization: "Bearer " + token } };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.error || "Request failed");
  }
  return binary ? response.blob() : response.json();
}

function textElement(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function tableRow(values) {
  const row = document.createElement("tr");
  for (const value of values) row.append(textElement("td", String(value)));
  return row;
}

function setPanel(name) {
  for (const button of document.querySelectorAll("[data-panel]")) {
    const selected = button.dataset.panel === name;
    button.setAttribute("aria-selected", String(selected));
    $(button.dataset.panel + "-panel").hidden = !selected;
  }
}

function renderHistory() {
  $("history").replaceChildren();
  $("run-count").textContent = state.runs.length;
  for (const run of state.runs) {
    const button = textElement("button", run.id.slice(0, 19));
    button.classList.toggle("selected", run.id === state.selected);
    button.append(textElement("small", run.stage.replaceAll("_", " ") + " · " + new Date(run.updated).toLocaleString()));
    button.addEventListener("click", async () => {
      state.selected = run.id;
      state.mapping = null;
      state.usage = null;
      $("mapping-confirm").checked = false;
      $("candidate-confirm").checked = false;
      await refresh();
    });
    $("history").append(button);
  }
  $("new-run").disabled = state.pending || state.runs.some((run) => busyStages.has(run.stage));
}

function mappingsAndUsages() {
  const analysis = state.run?.analysis;
  const mapping = analysis?.mapping_candidates.find((item) => item.id === state.mapping);
  const usages = mapping ? analysis.usages.filter((item) => item.kind === "request_field" && item.certainty === "confirmed" && item.operation === mapping.old_operation && item.change_ids.some((id) => mapping.change_ids.includes(id))) : [];
  return { mapping, usages };
}

function renderSelection() {
  const { mapping, usages } = mappingsAndUsages();
  const prior = state.usage;
  $("usage").replaceChildren();
  for (const usage of usages) {
    const option = textElement("option", usage.source.path + ":" + usage.source.start_line);
    option.value = usage.id;
    $("usage").append(option);
  }
  state.usage = usages.some((item) => item.id === prior) ? prior : usages[0]?.id || null;
  $("usage").value = state.usage || "";
  const usage = usages.find((item) => item.id === state.usage);
  $("mapping-detail").textContent = mapping ? "Proposed mapping. Old pointer: " + mapping.old_pointer + " · New pointer: " + mapping.new_pointer + (mapping.ambiguous ? " · AMBIGUOUS — requires resolution" : "") : "No proposed mapping is available.";
  $("source-location").textContent = usage ? usage.source.path + ":" + usage.source.start_line : "No confirmed request-key source location selected.";
  $("source-code").textContent = usage?.source.snippet || "No supported source evidence.";
  $("call-context").textContent = usage ? "Call context: " + usage.call_chain.join(" → ") : "";
  const supported = mapping?.kind === "request_field" && mapping.area === "request" && !mapping.ambiguous && usage;
  const covered = mapping && state.run.analysis.changes.length === mapping.change_ids.length && state.run.analysis.changes.every((change) => mapping.change_ids.includes(change.id));
  $("build").disabled = !supported || !covered || !$("actor").value.trim() || state.run.stage !== "analysis_ready" || !$("mapping-confirm").checked || state.pending || state.run.artifact_errors.length > 0;
  $("build-help").textContent = !supported ? "An unambiguous request mapping and confirmed source location are required." : !covered ? "Other contract changes remain; this profile supports one complete request-key rename." : !$("actor").value.trim() ? "Enter your local reviewer label above." : state.run.stage !== "analysis_ready" ? "This run has moved beyond mapping review; inspect its candidate or start a new analysis." : !$("mapping-confirm").checked ? "Confirm the mapping decision before creating a candidate." : "The server will recheck the reviewed report and original source before editing.";
}

function renderImpact() {
  const analysis = state.run.analysis;
  $("changes").replaceChildren();
  $("change-count").textContent = analysis ? analysis.changes.length + " changes" : "Analysis pending";
  if (!analysis) {
    $("mapping-review").hidden = true;
    $("coverage").hidden = true;
    return;
  }
  for (const change of analysis.changes) {
    $("changes").append(tableRow([change.kind.replaceAll("_", " "), change.old_operation || change.new_operation, (change.old_field || change.new_field || [change.area]).join(".")]));
  }
  const gaps = [...analysis.coverage_gaps, ...analysis.contract_issues];
  $("coverage").hidden = gaps.length === 0;
  $("coverage").textContent = gaps.length + " unresolved coverage / contract issues: " + gaps.map((item) => item.code).join(", ") + ". These block this deterministic candidate profile.";
  const prior = state.mapping;
  $("mapping").replaceChildren();
  for (const mapping of analysis.mapping_candidates) {
    const option = textElement("option", mapping.old_field.join(".") + " → " + mapping.new_field.join(".") + " (" + mapping.kind + ")");
    option.value = mapping.id;
    $("mapping").append(option);
  }
  state.mapping = analysis.mapping_candidates.some((item) => item.id === prior) ? prior : analysis.mapping_candidates[0]?.id || null;
  $("mapping").value = state.mapping || "";
  $("mapping-review").hidden = analysis.mapping_candidates.length === 0;
  renderSelection();
  if (gaps.length) $("build").disabled = true;
}

function renderCandidate() {
  const candidate = state.run.candidate;
  $("candidate-label").textContent = candidate ? (candidate.approved ? "Approved candidate" : "Review required") : "Not created";
  $("candidate-hash").textContent = candidate ? "Candidate SHA-256: " + candidate.context.candidate_tree_hash : "";
  $("diff").textContent = candidate?.diff || "Build a candidate from the Impact tab to inspect its diff.";
  $("approve").disabled = !candidate || !$("actor").value.trim() || state.run.stage !== "candidate_ready" || !$("candidate-confirm").checked || state.pending || state.run.artifact_errors.length > 0;
}

function renderVerification() {
  const report = state.run.verification;
  $("verify-note").textContent = state.meta.verification_note;
  $("verify").disabled = !state.meta.verification_platform_supported || !$("actor").value.trim() || state.run.stage !== "approved" || state.pending || state.run.artifact_errors.length > 0;
  const outcome = state.run.display_outcome;
  const verdict = $("verdict");
  verdict.classList.toggle("success", outcome === "VERIFIED_PATCH");
  verdict.replaceChildren(textElement("span", "OUTCOME", "eyebrow"), textElement("h2", outcome.replaceAll("_", " ")),
    textElement("p", report && !state.run.artifact_errors.length ? report.scope : "A plan, candidate, or approval is not executed verification evidence."));
  $("checks").replaceChildren();
  for (const check of report?.checks || []) {
    const passed = check.cases.filter((item) => item.status === "passed").length;
    $("checks").append(tableRow([check.phase.replaceAll("_", " "), check.kind.replaceAll("_", " "), passed + " / " + check.cases.length, check.status]));
  }
  $("limits").textContent = report ? [...report.limitations, report.error?.detail || ""].filter(Boolean).join(" · ") : "Verification runs the original against old/new APIs and the approved candidate against the new API. Complete registered cases and intact inputs are required.";
}

async function download(path, filename) {
  try {
    const blob = await request(path, undefined, true);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) { showError(error.message); }
}

function renderArtifacts() {
  $("artifacts").replaceChildren();
  for (const artifact of state.run.artifacts) {
    const item = document.createElement("li");
    const button = textElement("button", artifact.name);
    button.addEventListener("click", () => download("/api/runs/" + state.selected + "/artifacts/" + artifact.id, artifact.name.split("/").at(-1)));
    item.append(button, textElement("small", Math.ceil(artifact.bytes / 1024) + " KB", "muted"));
    $("artifacts").append(item);
  }
  $("events").replaceChildren();
  for (const event of state.run.events) {
    const item = document.createElement("li");
    item.append(textElement("strong", event.type.replaceAll("_", " ")), textElement("small", new Date(event.at).toLocaleString()), textElement("p", event.detail));
    $("events").append(item);
  }
}

function render() {
  renderHistory();
  $("empty").hidden = Boolean(state.run);
  $("review").hidden = !state.run;
  if (!state.run) return;
  const run = state.run;
  const busy = busyStages.has(run.stage);
  $("run-title").textContent = run.id;
  $("stage").textContent = run.stage.replaceAll("_", " ");
  $("stage").className = "badge " + (busy ? "warning" : ["failed", "interrupted", "cancelled"].includes(run.stage) ? "failed" : "neutral");
  $("progress").textContent = busy ? (run.cancelled ? "Cancellation requested. The bounded action will stop or finish without committing a new result." : "Action in progress. Source and evidence checks run before results are committed.") : "Revision " + run.revision + " · Original repository preserved · Review each step explicitly";
  $("cancel").hidden = !busy;
  $("cancel").disabled = state.pending || run.cancelled;
  $("export").disabled = busy || state.pending || run.artifact_errors.length > 0;
  const errors = [run.error, ...run.artifact_errors].filter(Boolean);
  $("run-error").hidden = !errors.length;
  $("run-error").textContent = errors.join("\n");
  renderImpact();
  renderCandidate();
  renderVerification();
  renderArtifacts();
}

async function refresh() {
  if (state.refreshing) { state.refreshAgain = true; return; }
  state.refreshing = true;
  try {
    const runs = await request("/api/runs");
    const selected = state.selected;
    const run = selected ? await request("/api/runs/" + selected) : null;
    if (selected !== state.selected) { state.refreshAgain = true; return; }
    if (run?.analysis_sha256 !== state.run?.analysis_sha256) $("mapping-confirm").checked = false;
    if (run?.candidate?.context_hash !== state.run?.candidate?.context_hash) $("candidate-confirm").checked = false;
    state.runs = runs;
    state.run = run;
    render();
  } catch (error) { showError(error.message); }
  finally {
    state.refreshing = false;
    if (state.refreshAgain) { state.refreshAgain = false; queueMicrotask(refresh); }
  }
}

async function action(name, extra = {}) {
  if (!state.run || state.pending) return;
  state.pending = true;
  showError("");
  render();
  try {
    await request("/api/runs/" + state.selected + "/actions", {
      action: name, revision: state.run.revision, actor: $("actor").value.trim(), ...extra,
    });
    $("mapping-confirm").checked = false;
    $("candidate-confirm").checked = false;
  } catch (error) { showError(error.message); }
  finally { state.pending = false; await refresh(); }
}

$("new-run").addEventListener("click", async () => {
  if (state.pending) return;
  state.pending = true;
  showError("");
  renderHistory();
  try {
    const run = await request("/api/runs", {});
    state.selected = run.id;
    state.mapping = null;
    state.usage = null;
    $("mapping-confirm").checked = false;
    $("candidate-confirm").checked = false;
    setPanel("impact");
  } catch (error) { showError(error.message); }
  finally { state.pending = false; await refresh(); }
});
$("mapping").addEventListener("change", () => { state.mapping = $("mapping").value; $("mapping-confirm").checked = false; renderSelection(); });
$("usage").addEventListener("change", () => { state.usage = $("usage").value; $("mapping-confirm").checked = false; renderSelection(); });
$("mapping-confirm").addEventListener("change", renderSelection);
$("candidate-confirm").addEventListener("change", renderCandidate);
$("actor").addEventListener("input", () => { if (state.run) { renderSelection(); renderCandidate(); renderVerification(); } });
$("build").addEventListener("click", () => action("build", { mapping_id: state.mapping, usage_id: state.usage, analysis_sha256: state.run.analysis_sha256, reviewed: $("mapping-confirm").checked }));
$("approve").addEventListener("click", () => action("approve", { context_hash: state.run.candidate.context_hash, reviewed: $("candidate-confirm").checked }));
$("verify").addEventListener("click", () => action("verify"));
$("cancel").addEventListener("click", () => action("cancel"));
$("export").addEventListener("click", () => download("/api/runs/" + state.selected + "/export", state.selected + ".zip"));
for (const button of document.querySelectorAll("[data-panel]")) button.addEventListener("click", () => setPanel(button.dataset.panel));

async function start() {
  try {
    if (!token) throw new Error("Open the complete workbench URL printed in your terminal, including its #token fragment.");
    state.meta = await request("/api/meta");
    $("repository").textContent = state.meta.repository;
    $("environment-note").textContent = state.meta.verification_note;
    await refresh();
    setInterval(() => { if (!state.pending && state.runs.some((run) => busyStages.has(run.stage))) refresh(); }, 1200);
  } catch (error) { showError(error.message); }
}
start();
