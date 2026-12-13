# API Migrant · Agent Stack 48

**Track 02 — Tools & Toolkits for AI Agents**
**Human+Tech Week — Human+AI Collaboration & Trust**
**Tags** · MCP, developer tools, JavaScript, Node.js, API migration, human oversight

## Short description

API Migrant lets a coding agent check whether a patch matches its approval, activity log and test results before a human reviews the change.

## Project description

A test report can travel with the wrong patch. In our customer API example, a developer approved a rename to `customer_id`. The tests passed. A later edit changed the field to `account_id`, leaving the green report in place.

API Migrant gives coding agents a read-only MCP tool that compares three Migration Studio exports. It checks the recorded proposal, follows the event chain, matches approval to the candidate and test plan, and checks the recorded execution scope. The agent can stop a mismatch, ask for a missing human decision or present consistent evidence to a reviewer.

The browser runs the same checks locally. Try the approved and changed versions, then attach an earlier log or inspect a pending approval. A reviewer can save a compact receipt without copying application source into it. The tool checks internal consistency. Authenticity depends on a trusted digest or another trusted source.

A development team can pilot it in an existing review queue. Compare the number of mismatched handoffs caught and the time developers spend checking evidence manually. The operator retains authority over tests, merging and release.

## Judge links

- [Source branch](https://github.com/AnanthKumar1810/api-migration-agent/tree/agent-stack-48)
- [Browser demo](https://raw.githack.com/AnanthKumar1810/api-migration-agent/agent-stack-48/agent-stack-48/index.html)
- [MCP integration and reproduction instructions](README.md)

## Build history

The entry is the new toolkit in `agent-stack-48/`. Its runtime is self-contained. The parent repository includes API Migration Agent 0.8.0 from December 6, 2026, earlier documentation and Windows qualification work, and the subsequent Migration Studio producer. The producer provides example data and an optional fixture generator. The entry claims the new evidence checker, MCP interface, client workflow, browser demo and tests. The prior migration engine, its archived releases and historical benchmarks belong to the parent project.

The submission branch starts from [2af65ac](https://github.com/AnanthKumar1810/api-migration-agent/commit/2af65ac8d61f6b11d90c2cae12984c8b19ff6053), which already includes all seven inspected branches. This preserves the dates and authors of the earlier work.
