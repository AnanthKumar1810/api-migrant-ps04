import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import test from "node:test";
import {auditMigration, LIMIT} from "./audit.mjs";

const read = name => readFileSync(new URL(name, import.meta.url), "utf8");
const {verified, waiting} = JSON.parse(read("./examples.json"));
const isolated = {
  review: read("../migration-studio/evidence/v1-5-live-export.json"),
  patch: read("../migration-studio/evidence/v1-5-live-patch.patch"),
  activity: read("../migration-studio/evidence/v1-5-live-trace.jsonl"),
};

for (const [label, args, expected] of [
  ["registered request", verified, "ready_for_review"],
  ["isolated tests", isolated, "ready_for_review"],
  ["pending approval", waiting, "needs_human_review"],
  ["changed line ending", {...verified, patch: verified.patch.trimEnd()}, "invalid_evidence"],
  ["wrong trace", {...verified, activity: waiting.activity}, "invalid_evidence"],
  ["changed run", {...verified, review: verified.review.replace("user_id", "alternate")}, "invalid_evidence"],
  ["digest mismatch", {...verified, expectedReviewSha256: "0".repeat(64)}, "invalid_evidence"],
  ["duplicate escaped key", {...verified, review: '{"format":1,"for\\u006dat":2}'}, "invalid_evidence"],
  ["size bound", {...verified, patch: "x".repeat(LIMIT + 1)}, "invalid_evidence"],
  ["broken JSON", {...verified, activity: "{x}"}, "invalid_evidence"],
  ["malformed event", {...verified, activity: "null"}, "invalid_evidence"],
  ["summary mismatch", {...verified, review: verified.review.replace("passed_declared_sample_checks", "unknown")}, "invalid_evidence"],
]) {
  test(label, async () => {
    const result = await auditMigration(args);
    assert.equal(result.status, expected, result.reason);
    assert.equal(result.authorization, "human_release_decision_required");
    assert.ok(!JSON.stringify(result).includes("create_customer"));
  });
}

test("isolated response mapping and pinned digest", async () => {
  const review = read("../migration-studio/evidence/v1-6-custom-review.json");
  const {run, integrity_sha256} = JSON.parse(review);
  const args = {review, activity: run.events.map(e => JSON.stringify(e)).join("\n"),
    patch: run.candidate.diff, expectedReviewSha256: integrity_sha256};
  const result = await auditMigration(args);
  assert.equal(result.status, "ready_for_review", result.reason);
  assert.equal(result.checks.length, 5);
});

test("MCP subprocess discovers the tool and takes all three routes", () => {
  const demo = fileURLToPath(new URL("./demo.mjs", import.meta.url));
  const run = spawnSync(process.execPath, [demo], {encoding: "utf8", timeout: 10000});
  assert.equal(run.status, 0, run.stderr);
  assert.match(run.stdout, /ready_for_review.*\n.*invalid_evidence.*\n.*needs_human_review/);
});
