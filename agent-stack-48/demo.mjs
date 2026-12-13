// A deterministic client makes the agent's branching policy reproducible offline.
import {spawn} from "node:child_process";
import {createInterface} from "node:readline";
import {fileURLToPath} from "node:url";
import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";

const examples = JSON.parse(await readFile(new URL("./examples.json", import.meta.url), "utf8"));
const server = spawn(process.execPath, [fileURLToPath(new URL("./mcp.mjs", import.meta.url))],
  {stdio: ["pipe", "pipe", "inherit"]});
const lines = createInterface({input: server.stdout})[Symbol.asyncIterator]();
let counter = 0;
function send(message) {
  server.stdin.write(JSON.stringify({jsonrpc: "2.0", ...message}) + "\n");
}
async function request(method, params) {
  const id = ++counter;
  send({id, method, params});
  const response = JSON.parse((await lines.next()).value);
  assert.equal(response.id, id);
  assert.equal(response.error, undefined, response.error?.message);
  return response.result;
}
const routes = {
  ready_for_review: "Send to a human reviewer",
  needs_human_review: "Ask the operator for approval or checks",
  invalid_evidence: "Stop and request matching exports",
};
try {
  await request("initialize", {protocolVersion: "2025-11-25", capabilities: {},
    clientInfo: {name: "migration-review-router", version: "1.0"}});
  send({method: "notifications/initialized"});
  const {tools} = await request("tools/list");
  const tool = tools.find(item => item.name === "audit_migration");
  assert.ok(tool?.annotations.readOnlyHint);
  console.log("Discovered MCP tool", tool.name);
  for (const [scenario, args, expected] of [
    ["Approved", examples.verified, "ready_for_review"],
    ["Patch changed", {...examples.verified, patch: examples.verified.patch.replace("customer_id", "account_id")}, "invalid_evidence"],
    ["Approval pending", examples.waiting, "needs_human_review"],
  ]) {
    const output = await request("tools/call", {name: tool.name, arguments: args});
    const receipt = JSON.parse(output.content[0].text);
    assert.equal(receipt.status, expected);
    console.log(scenario, "→", receipt.status, "→", routes[receipt.status]);
  }
} finally {
  server.stdin.end();
}
