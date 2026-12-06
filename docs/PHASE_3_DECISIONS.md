# Phase 3 decisions

| Decision | Options considered | Choice and consequence |
| --- | --- | --- |
| Contract comparison | External oasdiff binary; bounded Python adapter | Use a separately named bounded adapter with explicit limitations. No pinned external binary was available in this environment. We do not claim oasdiff equivalence or complete OpenAPI compatibility. A future adapter can retain the same evidence boundary. |
| Source analysis | Text search; AST abstraction; full language-server dataflow | Use AST abstraction for the supported profile: it preserves key/call provenance without executing imports. Full Python resolution remains outside the guarantee and unresolved flows remain visible. |
| Rename identification | Similarity-based automatic rename; proposed mapping with review | Structural shape generates proposals only. Type equality cannot distinguish renamed fields from fields with different meanings. |
| Execution | Import consumers to inspect runtime values; read source only | Parse source only. Existing user tests and consumer dependencies are not run during analysis. Execution remains behind Phase 2 isolation. |
| Report contract | Reuse executed evidence; separate analysis schema | Separate schema with execution fixed false and verification fixed NOT_PERFORMED. Existing verdict policy cannot mistake a static report for executed proof. |
| Windows validation | Custom partial schema checker; same standard via PowerShell | Fixed Test-Json invocation when jsonschema is absent. Malformed input fails; validation is never bypassed. |
| Release form | Reuse 0.2 wheel; source-only 0.3 release | Deliver tested source. Reusing a stale wheel would silently omit the new implementation. |

Technical references: [OpenAPI 3.0.3](https://spec.openapis.org/oas/v3.0.3.html), [OpenAPI 3.1.0](https://spec.openapis.org/oas/v3.1.0.html), [Python 3.12 AST](https://docs.python.org/3.12/library/ast.html), [HTTPX API](https://www.python-httpx.org/api/), [Requests API](https://requests.readthedocs.io/en/latest/api/), and [PowerShell Test-Json](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/test-json).
