export const LIMIT = 2 * 1024 * 1024;
const encoder = new TextEncoder();
const hex = /^[a-f0-9]{64}$/;
const object = value => value !== null && typeof value === "object" && !Array.isArray(value);

// Studio's Python encoder hashes the original spelling of numbers (for example,
// 1.0 and 1e-07). Retain each JSON numeric token, even beyond JS safe precision.
class JsonNumber {
  constructor(source) {
    this.source = source;
  }
}

function parse(text) {
  if (typeof text !== "string" || text.length > LIMIT || encoder.encode(text).length > LIMIT) {
    throw new Error("Each input must be UTF-8 text of at most 2 MiB.");
  }
  const token = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}\[\]:,]/y;
  const space = /[ \t\r\n]*/y;
  let position = 0;
  function peek() {
    space.lastIndex = position;
    space.exec(text);
    position = space.lastIndex;
    token.lastIndex = position;
    const match = token.exec(text);
    if (!match) throw new Error("Malformed JSON evidence.");
    return match[0];
  }
  function take(expected) {
    const value = peek();
    if (expected && value !== expected) throw new Error("Malformed JSON evidence.");
    position += value.length;
    return value;
  }
  function value(depth) {
    if (depth > 100) throw new Error("JSON nesting exceeds 100 levels.");
    const start = take();
    if (start === "{") {
      const result = Object.create(null);
      if (peek() !== "}") {
        for (;;) {
          const rawKey = take();
          if (!rawKey.startsWith('"')) throw new Error("Malformed JSON evidence.");
          const key = JSON.parse(rawKey);
          if (Object.hasOwn(result, key)) throw new Error("Duplicate JSON keys are ambiguous.");
          take(":");
          result[key] = value(depth + 1);
          if (peek() !== ",") break;
          take(",");
        }
      }
      take("}");
      return result;
    }
    if (start === "[") {
      const result = [];
      if (peek() !== "]") {
        for (;;) {
          result.push(value(depth + 1));
          if (peek() !== ",") break;
          take(",");
        }
      }
      take("]");
      return result;
    }
    return /^[-0-9]/.test(start) ? new JsonNumber(start) : JSON.parse(start);
  }
  const result = value(0);
  if (!/^[ \t\r\n]*$/.test(text.slice(position))) throw new Error("Trailing content after JSON evidence.");
  return result;
}

function compareKeys(left, right) {
  const a = Array.from(left, character => character.codePointAt(0));
  const b = Array.from(right, character => character.codePointAt(0));
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (a[i] !== b[i]) return a[i] - b[i];
  }
  return a.length - b.length;
}

function canonical(value) {
  if (value instanceof JsonNumber) return value.source;
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (object(value)) {
    return "{" + Object.keys(value).sort(compareKeys)
      .map(key => JSON.stringify(key) + ":" + canonical(value[key])).join(",") + "}";
  }
  return JSON.stringify(value);
}

async function hash(text) {
  const digest = await globalThis.crypto.subtle.digest("SHA-256", encoder.encode(text));
  return Array.from(new Uint8Array(digest), number => number.toString(16).padStart(2, "0")).join("");
}

const digest = value => hash(canonical(value));
const numberIs = (value, expected) => value instanceof JsonNumber && value.source === String(expected);
const same = (left, right) => canonical(left) === canonical(right);
const requireCheck = (condition, message) => {
  if (!condition) throw new Error(message);
};

const modes = new Map([
  ["isolated_custom_unittest", ["verify-custom", "Supplied isolated tests"]],
  ["registered-customer-request-v1", ["verify", "Registered request checks"]],
  ["registered_response_behavior", ["verify", "Registered response checks"]],
]);

export async function auditMigration({review, patch, activity, expectedReviewSha256} = {}) {
  const checks = [];
  let candidateSha256 = null;
  let patchSha256 = null;
  let reviewSha256 = null;
  let evidenceScope = null;
  const result = (status, reason) => ({
    format: "api-migrant-audit/1", status, reason, checks, reviewSha256, candidateSha256,
    patchSha256, evidenceScope, authorization: "human_release_decision_required",
  });
  try {
    const envelope = parse(review);
    const run = envelope?.run;
    requireCheck(envelope?.format === "migration-studio-review/1" && object(run), "Unsupported review file format.");
    reviewSha256 = await digest(run);
    requireCheck(reviewSha256 === envelope.integrity_sha256, "The saved review digest differs from its contents.");
    if (expectedReviewSha256 !== undefined) {
      requireCheck(typeof expectedReviewSha256 === "string" && hex.test(expectedReviewSha256), "The expected review digest must be 64 lowercase hexadecimal characters.");
      requireCheck(expectedReviewSha256 === reviewSha256, "The review differs from the independently supplied digest.");
    }
    checks.push("review_digest_matches");

    requireCheck(typeof activity === "string" && activity.length <= LIMIT && encoder.encode(activity).length <= LIMIT,
      "Activity must be UTF-8 text of at most 2 MiB.");
    const lines = activity.trimEnd().split(/\r?\n/);
    requireCheck(lines.length <= 1000, "The activity file exceeds 1000 events.");
    const trace = lines.map(parse);
    requireCheck(numberIs(run.trace_version, 1) && Array.isArray(run.events) && same(trace, run.events),
      "The activity file differs from the activity embedded in the review.");
    requireCheck(object(run.input) && await digest(run.input) === run.input_hash, "The input digest differs from the reviewed inputs.");
    let previous = null;
    for (const [index, event] of trace.entries()) {
      const {event_hash, ...payload} = event ?? {};
      requireCheck(numberIs(event?.sequence, index + 1) && event.previous_hash === previous
        && event.input_hash === run.input_hash && event_hash === await digest(payload), "The activity hash chain is inconsistent.");
      previous = event_hash;
    }
    requireCheck(previous === run.trace_head, "The final activity digest differs from the reviewed head.");
    checks.push("activity_matches_review_and_hash_chain");

    const candidate = run.candidate;
    if (!candidate) return result("needs_human_review", "This migration has no candidate patch.");
    requireCheck(typeof patch === "string" && patch.length <= LIMIT && encoder.encode(patch).length <= LIMIT,
      "Patch must be UTF-8 text of at most 2 MiB.");
    requireCheck(typeof candidate.diff === "string" && candidate.diff.length > 0 && patch === candidate.diff,
      "The supplied patch differs from the reviewed diff.");
    requireCheck(Array.isArray(candidate.files) && await digest(candidate.files) === candidate.candidate_hash,
      "The candidate files differ from the reviewed candidate digest.");
    const proposed = trace.findLast(event => event.action === "candidate");
    requireCheck(candidate.source_hash === run.input_hash
      && proposed?.candidate_hash === candidate.candidate_hash
      && proposed.details?.attempt?.diff === candidate.diff,
    "The proposed diff or source differs from the recorded candidate.");
    candidateSha256 = candidate.candidate_hash;
    patchSha256 = await hash(patch);
    checks.push("patch_matches_reviewed_candidate");

    if (run.approved !== true) return result("needs_human_review", "Approve the exact candidate in Migration Studio before handoff.");
    const approval = run.approval;
    const verification = run.verification;
    const mapping = candidate.semantic_mapping_hash ?? null;
    if (mapping !== null || candidate.semantic_mapping != null) {
      const {mapping_hash, ...fields} = candidate.semantic_mapping ?? {};
      requireCheck(mapping_hash === mapping && same(run.semantic_mapping, candidate.semantic_mapping)
        && await digest({input_hash: run.input_hash, mapping: fields}) === mapping,
      "The semantic mapping differs from the reviewed transformation.");
    }
    const plan = run.verification_plan ?? null;
    const planHash = plan === null ? null : await digest(plan);
    requireCheck(approval?.candidate_hash === candidateSha256
      && (approval.semantic_mapping_hash ?? null) === mapping
      && (run.verification_plan_hash ?? null) === planHash
      && (approval.verification_plan_hash ?? null) === planHash,
    "Approval, candidate, mapping or test-plan identities differ.");
    const latestApproval = trace.findLastIndex(event => event.action === "approve");
    requireCheck(latestApproval >= 0 && trace[latestApproval].candidate_hash === candidateSha256
      && (trace[latestApproval].details?.verification_plan_hash ?? null) === planHash
      && !trace.slice(latestApproval + 1).some(event => [
        "candidate", "comment", "reject", "map-response", "verification-plan",
      ].includes(event.action)), "The activity has no current candidate approval.");
    checks.push("current_candidate_approval_matches");

    if (!verification) return result("needs_human_review", "Run authorized verification for the current candidate.");
    requireCheck(await digest(verification) === run.verification_hash
      && verification.candidate_hash === candidateSha256
      && (verification.semantic_mapping_hash ?? null) === mapping, "The verification result belongs to different evidence.");
    const latest = trace.at(-1);
    requireCheck(latestApproval < trace.length - 1 && latest?.candidate_hash === candidateSha256
      && same(latest.details?.verification, verification), "The supplied result is missing from the final activity event.");
    const mode = modes.get(verification.mode ?? verification.test_profile);
    if (!mode || verification.status !== "passed" || verification.executed !== true
        || envelope.application_code_verified !== true) {
      return result("needs_human_review", "The evidence does not show passing application checks for the current candidate.");
    }
    requireCheck(latest.action === mode[0], "The final activity disagrees with the verification mode.");
    const custom = mode[0] === "verify-custom";
    const expectedStatus = custom ? "passed_supplied_isolated_checks" : "passed_declared_sample_checks";
    requireCheck(envelope.verification_status === expectedStatus && envelope.mapping_examples_passed === false
      && run.stage === "results" && numberIs(run.revision, trace.length),
    "The export summary disagrees with the recorded result.");
    if (custom) {
      requireCheck(planHash !== null && verification.verification_plan_hash === planHash,
        "The isolated result did not use the approved test plan.");
    }
    evidenceScope = mode[1];
    checks.push("passing_scoped_checks_match_current_candidate");
    return result("ready_for_review", "The bundle is internally consistent. A human reviewer can assess the check scope and decide what to do next.");
  } catch (error) {
    return result("invalid_evidence", error instanceof SyntaxError ? "Malformed JSON evidence." : error.message);
  }
}
