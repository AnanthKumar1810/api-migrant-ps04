# Current support — Migration Studio 1.5

| Capability | Supported boundary |
| --- | --- |
| Contracts | OpenAPI 3.0 JSON, bounded structural subset; composed schemas are not automatic migrations |
| Request/query rename | One unambiguous primitive-compatible removed/added field, human meaning confirmation |
| Literal/local payload | Direct requests/httpx functions; literal dict or sole-use straight-line alias up to two assignments |
| Shared helper | One pure dictionary-returning same-module or absolute-import helper; positional simple arguments; call-site expansion only |
| HTTPX instance | Literal-base nonescaping with-Client block; no custom transport, prefix base, dynamic rebinding or escape |
| Transport | Bounded unique-operationId GET-query → POST-JSON, equivalent fields and explicit origins |
| Response | Explicit required primitive 200 JSON path; identity or integer cents ÷ 100; no arrays/optional defaults/arbitrary formulas |
| Custom tests | Separate top-level unittest files; standard library + bundled HTTPX; mocked external behavior |
| Isolation | Qualified Linux x86-64; Windows uses WSL2 Ubuntu with Python and bubblewrap |
| Deployment | Single local operator, synchronous jobs, JSON state, maximum 200 runs per state directory |

[Architecture](ARCHITECTURE.md) · [Security](SECURITY.md) · [Run guide](README.md)
