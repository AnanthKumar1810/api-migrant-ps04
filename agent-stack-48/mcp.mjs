import {createInterface} from "node:readline";
import {auditMigration} from "./audit.mjs";

const tool = {
  name: "audit_migration",
  description: "Compare a Migration Studio review JSON, patch and activity JSONL as raw text. Route the result to a human. No release or execution is authorized.",
  annotations: {readOnlyHint: true, destructiveHint: false, openWorldHint: false, idempotentHint: true},
  inputSchema: {
    type: "object", additionalProperties: false, required: ["review", "patch", "activity"],
    properties: {
      review: {type: "string", description: "Original review JSON text, including number formatting."},
      patch: {type: "string", description: "Exact unified diff, including final newline."},
      activity: {type: "string", description: "Activity JSONL text."},
      expectedReviewSha256: {type: "string", pattern: "^[a-f0-9]{64}$", description: "Independently stored run digest."},
    },
  },
};
const versions = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
let state = "start";
function send(message) {
  process.stdout.write(JSON.stringify({jsonrpc: "2.0", ...message}) + "\n");
}
async function dispatch(request) {
  const {id, method, params} = request ?? {};
  const fail = (code, message) => send({id: id ?? null, error: {code, message}});
  if (request?.jsonrpc !== "2.0" || typeof method !== "string") return fail(-32600, "Invalid request");
  if (id === undefined) {
    if (method === "notifications/initialized" && state === "opening") state = "ready";
    return;
  }
  const reply = result => send({id, result});
  if (method === "ping") return reply({});
  if (method === "initialize") {
    if (state !== "start" || typeof params?.protocolVersion !== "string") return fail(-32602, "Invalid initialization");
    state = "opening";
    return reply({
      protocolVersion: versions.includes(params.protocolVersion) ? params.protocolVersion : versions[0],
      capabilities: {tools: {listChanged: false}},
      serverInfo: {name: "api-migrant", version: "1.0.0"},
    });
  }
  if (state !== "ready") return fail(-32002, "Initialize the server first");
  if (method === "tools/list") return reply({tools: [tool]});
  if (method !== "tools/call") return fail(-32601, "Unknown method");
  const args = params?.arguments;
  if (params?.name !== tool.name || !args || typeof args !== "object"
      || !tool.inputSchema.required.every(key => typeof args[key] === "string")
      || Object.keys(args).some(key => !Object.hasOwn(tool.inputSchema.properties, key))) {
    return fail(-32602, "Expected audit_migration and raw review, patch and activity strings");
  }
  const receipt = await auditMigration(args);
  reply({content: [{type: "text", text: JSON.stringify(receipt)}], isError: false});
}

for await (const line of createInterface({input: process.stdin, crlfDelay: Infinity})) {
  try {
    await dispatch(JSON.parse(line));
  } catch {
    send({id: null, error: {code: -32700, message: "Invalid JSON-RPC message"}});
  }
}
