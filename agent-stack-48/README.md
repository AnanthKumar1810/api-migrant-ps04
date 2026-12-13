# API Migrant

**A read-only MCP tool for coding agents that check API migration handoffs.** A developer approves a patch, the tests pass, and someone edits one more line. A green test summary still looks convincing. API Migrant checks whether the files in front of the agent match the review and recorded checks.

[Open the interactive demo](https://raw.githack.com/AnanthKumar1810/api-migration-agent/agent-stack-48/agent-stack-48/index.html) · [Submission details](SUBMISSION.md) · [Studio producer](../migration-studio/README.md)

## Try the workflow

Use Node.js 22 or newer. The tool needs no dependencies, API key or network after checkout.

```sh
git clone --branch agent-stack-48 --single-branch https://github.com/AnanthKumar1810/api-migration-agent.git
cd api-migration-agent
node agent-stack-48/demo.mjs
node --test agent-stack-48/audit.test.mjs
```

The demo starts the MCP server over stdio, negotiates the protocol, discovers the tool and routes three calls through a deterministic client. It simulates the routing decisions a coding agent can make. It prints the next action and makes zero external writes.

| Input | Receipt status | Agent action |
| --- | --- | --- |
| Approved change to `customer_id`, with recorded checks | `ready_for_review` | Hand the evidence to a developer |
| A later edit to `account_id` | `invalid_evidence` | Stop and request matching files |
| Proposal awaiting approval | `needs_human_review` | Ask the operator to review and authorize checks |

The browser demo also tests a log from an earlier revision. **Open local files** checks your Studio exports in the browser. **Save JSON** downloads the receipt. For a standalone offline copy, run `node agent-stack-48/offline.mjs` from the repository root and open `API-Migrant.html`.

## Connect an agent

In a client that accepts an `mcpServers` configuration, use the absolute path to the checkout. On Windows use forward slashes in the path.

```json
{
  "mcpServers": {
    "api-migrant": {
      "command": "node",
      "args": ["/absolute/path/to/api-migration-agent/agent-stack-48/mcp.mjs"]
    }
  }
}
```

Give the agent the following instruction with access to the three exported files.

> Call audit_migration with the raw review JSON, patch and activity JSONL. Preserve whitespace in the patch and numeric tokens in the review. Return the receipt and a recommended next action. Stop on invalid evidence. Refer incomplete evidence to the operator. Only send a consistent bundle for human review. Leave release decisions to the developer.

The arguments are UTF-8 strings named `review`, `patch` and `activity`. The optional `expectedReviewSha256` is the 64-character lowercase run digest stored independently at review time. Each input is limited to 2 MiB, JSON nesting to 100 levels and activity to 1,000 events. The MCP result contains one text block holding the JSON receipt. The agent receives the decision, reason, completed checks, scope, relevant digests and the human decision requirement. The tool accepts no file paths or shell commands. The calling agent can see the files, so use the browser or a trusted local client for private code.

## What the checker does

1. [audit.mjs](audit.mjs) reads the Studio v1 export, rejects duplicate keys and recomputes the run digest. It preserves Python's serialized number tokens and orders keys by Unicode code point.
2. It compares the separate log with embedded events, checks their order and SHA-256 links, and verifies the input snapshot.
3. It compares the exact patch with the candidate and recorded proposal, then checks the candidate files and their source identity.
4. It checks the current approval against the candidate, mapping and saved test plan. A changed plan or a revoked approval requires a new decision.
5. It binds the final verification event to the candidate and evaluates the recorded scope. Registered request or response checks and isolated application tests can qualify. Data-only examples and pending checks require operator review.

The [browser](index.html) and [MCP server](mcp.mjs) call the same library. The toolkit compares records. It neither reruns tests nor applies the patch. A person who can rewrite the full bundle can recompute its hashes. Pin a trusted digest separately if you need to detect replacement of the whole run. A passing result establishes internal consistency within this scope. The reviewer still assesses coverage and release risk.

## Reproduce the sample

The included examples use synthetic data. With Python 3.12+, run `python agent-stack-48/fixtures.py` to regenerate them through the sibling Studio workflow, including the registered loopback HTTP fixture. This refreshes IDs and timestamps. Re-run the Node tests afterward. The recorded original passed 4/4 on the old contract and 0/4 on the new contract. The reviewed candidate passed 4/4 on the new contract. These counts measure one producer fixture. The checker tests exercise separate evidence-handling decisions.
