# Phase 1 explained: from a useful idea to an engineering contract

## 1. Start with what an engineer needs to know

Imagine you maintain an invoice service. The provider changes its request field and nests the returned invoice ID. You can ask a coding model to change both. But tomorrow another engineer asks: did you find every relevant use, what behavior did you preserve, and how do I reproduce the result? A patch alone cannot answer those questions.

That is why Phase 1 defines a contract before a repair loop. A contract is an agreed boundary: what information goes in, what each component may do, what evidence comes out and what the result means. This gives later code a coherent target rather than several modules inventing different meanings of success.

## 2. Choose a narrow, useful first customer

We considered a public SaaS tool, an internal team service and a local assistant. Local-first is the selected starting point because engineers can keep repository custody, inspect changes and supply fixtures without us immediately operating a public arbitrary-code platform. It still needs isolation: local code, dependencies and build hooks can damage the machine. Local-first reduces operational surface; it does not make execution safe by assumption.

We target Python with synchronous requests/httpx adapters. urllib-only would simplify a demo but constrain professional use. All languages and clients would multiply analysis and test behavior before one path is dependable. The selected boundary is a practical first release, not a claim that other choices are inherently worse.

See [PRODUCT](PRODUCT.md) and [SUPPORT](SUPPORT.md).

## 3. Separate responsibilities before choosing frameworks

One giant agent could read code, execute commands and declare that it fixed the problem. That makes it hard to know whether the agent changed the application correctly or merely changed the test. At the other extreme, building a separate network service for every component adds distributed failures before the migration engine works.

We choose a modular Python core and separate execution workers. The model proposes. The patch policy limits what can change. The worker executes in a prepared environment. The evaluator compares evidence with independent expectations. CLI and browser are interfaces to the same core. A more attractive interface cannot change the definition of a verified patch.

See [ARCHITECTURE](ARCHITECTURE.md) and decisions ADR-02/07 in [DECISIONS](DECISIONS.md).

## 4. Make configuration a checked interface

Suppose an engineer types `baseline_required: "false"`. A permissive parser might coerce it or ignore a misspelled field. A safety rule should not depend on that ambiguity. Our schemas require real booleans, reject unknown settings and require named behavioral checks. Additional semantic checks catch relationships a field type cannot express, such as an editable root overlapping a protected test directory.

The example is deliberately conservative: repair is off, model use is off and external source sharing is off. Turning a switch on is not enough to make the product executable. A future readiness command must also verify source, fixtures, dependencies and worker availability. This distinguishes structurally valid configuration from operational readiness.

JSON was chosen first because it has a strict data representation and readily available validators. YAML may be more comfortable for engineers, but its safe parsing profile should map into the same normalized contract. We should not maintain two subtly different policies.

See [CONFIGURATION](CONFIGURATION.md), [project example](../examples/project.json) and [schema](../schemas/project.schema.json).

## 5. Explain why a patch hash is not enough

Assume you approved a patch yesterday. Today someone changes the fixture to always return a successful invoice, or changes the dependency version. The patch text is unchanged but the evidence no longer means the same thing. Therefore approval binds the candidate together with source, specifications, environment, fixture, guidance, effective configuration and policy version.

Hashes are identities, not truth detectors. An untrusted program can print a plausible hash. Later phases must compute hashes from actual artifacts and preserve custody. The reference checker only detects inconsistencies among the supplied records; it cannot prove that Python was executed.

See [DATA_CONTRACTS](DATA_CONTRACTS.md).

## 6. Decide what green actually means

An HTTP 200 confirms one network-level observation. It does not establish the correct invoice ID, amount, error propagation or other application effects. An agent-generated test may repeat the same mistake as the patch. That is why verification combines existing checks with trusted behavioral cases. The old baseline must pass, the original must exhibit the new-API regression, and the approved candidate must pass complete required cases under the recorded context.

If a test never ran, the answer is incomplete evidence, not success. If the old application was already broken, the answer is invalid baseline, not a migration failure. If the new schema introduces `amount_cents` without explaining units, the answer is review, not an invented conversion. These distinctions are part of the product, not just error text.

The reference policy is executable so these meanings can be challenged now. Tests deliberately feed it stale approval, mismatched source, empty collection, skips, timeouts and a model-written success declaration. Passing those tests means the policy handled fabricated examples correctly. It does not mean a real migration works.

See [ACCEPTANCE](ACCEPTANCE.md) and [reference policy](../tools/contract-policy.cjs).

## 7. Be honest about what exists at the end of this phase

We now have the foundation that later implementation must satisfy: product requirements, supported profiles, architecture, configuration, schemas, outcome semantics, a threat model, decisions and a concrete next-phase backlog. We do not yet have source analysis, Docker workers, a configured model, a patched invoice client or a production service.

The Python runtime remains to be resolved before execution work. We used the available Node runtime for lightweight reference checks and PowerShell's installed standards validator for JSON Schema. This is tooling for the contracts, not a change of product language.

Next we build a real original consumer, controlled old/new API fixtures and isolated execution. Once the old consumer works against v1 and fails against v2 for the intended reason, we have a factual starting point for analysis and repair. That is the first result worth trusting.

See [PHASE_2_HANDOFF](PHASE_2_HANDOFF.md).
