# Phase 2: reproducible execution, implemented

Prepared 5 December 2026. Release 0.2.0. The eight-phase professional-product roadmap governs this release; hackathon scheduling does not.

## What changed from Phase 1

Phase 1 defined what evidence should mean. Phase 2 now executes a real original consumer against controlled old/new APIs and captures the observations. It deliberately stops before impact analysis or repair. A normal demonstration therefore finishes as NEEDS_REVIEW rather than VERIFIED_PATCH.

| Handoff item | Implementation | Evidence |
| --- | --- | --- |
| E-01 runtime readiness | Python 3.12, bubblewrap, util-linux namespaces; active doctor | Nine real probes, not executable-name checks alone |
| E-02 strict configuration | Duplicate-key/non-finite rejection; original JSON Schemas; cross-field policy | Schema negatives and 29 JS/Python outcome/reason conformance vectors |
| E-03 snapshots | Descriptor-relative no-follow reads, file identity checks, link/special-file rejection, source bounds, exact-byte hashing and read-only copies | Mutation, traversal, link, size and repeatability tests |
| E-04 preparation | Local wheelhouse, exact SHA-256 lock, pure Python wheels only, no source builds or network | Actual isolated pip installation of a first-party dependency; corrupt lock/wheel rejected |
| E-05 invoice fixture | Old customer_name/id and new buyer_name/data.id; differing IDs and rejected amount | Original behavior 3/3 on v1; 1/3 on v2 |
| E-06 execution | Fresh network/PID/mount/user namespaces, controlled loopback API, structured unittest and behavior adapters | Actual old/new result matrix and raw bounded logs |
| E-07 supervision | Timeouts, cancellation, no-fork/exec seccomp, memory/CPU limits, output caps, worker leases, parent-death handling and recovery | Real cancellation and killed-controller tests; no unsafe fallback |
| E-08 artifacts | Atomic JSON, source/context/log identities, SQLite journal, export manifest and verification | Fresh-run context match, tamper/unindexed-file rejection and package smoke test |

## Why native namespaces instead of Docker

The restored environment has no Docker executable or daemon. It does permit unprivileged Linux namespaces and bubblewrap. We tested those capabilities before choosing a backend. The qualified profile creates a private network with loopback, then a restricted filesystem and process tree. There is no conditional switch to ordinary host execution.

Bubblewrap's direct network setup needed a netlink operation blocked by the host policy. A trusted bootstrap instead creates the network namespace through util-linux unshare and enables its private loopback through ioctl. Bubblewrap retains that already-private namespace while creating its other namespaces. The doctor verifies namespace identities, fixture connectivity and denied egress, so accidentally retaining the host network does not pass readiness.

This is a local Linux x86-64 profile, not a Docker image, OCI reproducibility claim or public hostile-code service. The host kernel and installed sandbox tools remain trusted. Windows/macOS require a separately qualified Linux environment; this release has not validated WSL or other machines.

## Preparation and execution are different operations

The supplied first-party invoice-codec wheel is built deterministically from fixtures/dependency/invoice_codec.py. Its byte hash is in requirements.lock. Validation rejects URLs, unpinned artifacts, source distributions, symlinks, oversized expansion, startup .pth files, native binaries and wheel data/script installation. pip uses no index, no dependency resolution, required hashes, no compilation and no cache. The dependency is installed only inside the preparation sandbox into a dedicated output directory.

The output tree is hashed. During checking it is mounted read-only. The checking interpreter starts without site initialization and sees only the prepared dependency and selected source roots. Preinstalled site-packages are masked. Preparation uses the trusted runtime pip, whose bytes contribute to the environment fingerprint. There is no dependency download/build fallback.

All dependencies needed by a custom fixture must be supplied in the locked wheelhouse. The current registry contains only the invoice fixture and unittest result adapter. This is not a generic arbitrary-repository build system or a claim of full transitive dependency resolution.

## What isolation actually enforces

The checking root exposes read-only /usr and required runtime libraries, the read-only source, fixture and harness, private /proc and /dev, and ephemeral /tmp. It does not expose the host home or workspace. The supervisor and bubblewrap receive a scrubbed environment. The worker receives no model/GitHub/production credentials.

Evaluated Python cannot fork, exec, create threads, signal peers, ptrace, enter new namespaces, mount filesystems or create io_uring. A seccomp ABI check prevents using a different syscall ABI to bypass the filter. Resource controls limit address space, CPU seconds, file sizes and descriptors per evaluated process; CPU affinity bounds cores for the harness. The trusted process graph is fixed and remains below the configuration's minimum PID ceiling of 16. This is stronger than permitting arbitrary subprocess creation, but is not a cgroup-wide memory/PID limit. Threaded/subprocess-heavy projects are unsupported.

The doctor checks: source writes denied; a real host canary hidden; fork denied; external documentation-address connection denied; environment sentinel removed; root read-only; PID namespace private; network namespace private; and loopback fixture reachable. None of these probes constitutes a general security audit.

## Evidence and verification scope

The controller owns the fixture manifest and compares observed output values with the expected values. A hard-coded first invoice ID fails the second case. A printed success message without structured case collection fails the test adapter. Unit tests still run untrusted code inside a worker, and a determined malicious test could deceive an in-process unittest observer. For that reason Phase 2 does not issue verified repair claims or claim the final independent verifier is complete.

Source, effective config, contracts, migration guidance, fixture/harness and runtime identities are recorded. The native environment fingerprint covers interpreter/stdlib, trusted pip, sandbox binaries and their linked libraries, kernel version, execution policy, worker assets, controller source and controller dependency versions. It is not a portable container-image digest. Cached fingerprinting assumes an administrator does not replace the trusted runtime during one controller process.

Tree hashing version api-migration-tree-v1 hashes sorted paths and exact bytes with big-endian 64-bit lengths. Configuration hashing uses finite, ASCII-escaped, sorted JSON without whitespace. UTF-8 bytes and line endings are not normalized. Source input selection excludes VCS/cache/environment/key material and common non-execution metadata (.gitignore, .gitattributes, .editorconfig, .github); other unsupported root-dot or non-ASCII paths are rejected before execution. Exclusions are not a secret detector and excluded runtime configuration is not supported implicitly.

## Cancellation, crashes and exports

One worker lease is held per local store. Cancellation is persisted and audited. Finalization serializes accepted cancellation against terminal state/artifact writing; cancelling a completed run does not retroactively alter it. Losing the controller triggers worker parent-death protection. Recovery checks PID start identity, marks partial work incomplete, preserves observations, and indexes a recoverable export without resuming execution.

Every run produces either a schema-valid evidence bundle or explicit failure.json. Incomplete setup is never fabricated into a successful bundle. Logs are size-bounded and redact common credential formats; this is not exhaustive secret detection. The export manifest detects changed, missing and unindexed files, including unexpected hidden files. It detects integrity mismatches, not authenticity against an operator capable of replacing the manifest and every artifact. A shared/untrusted service needs stronger custody and authorization in later phases.

## Run and inspect

Use the README commands. Baseline exit 2 is expected for this example because analysis remains pending. Read REPORT.md, evidence-bundle.json, environment.json, doctor.json, fixture-manifest.json, preparation.log and logs/. Inspect integrity.json and run verify-export on the artifact directory. status, cancel and recover use the same local SQLite store. export creates a new zip and refuses overwriting an existing file.

The release includes actual validation output, source, an installable Python wheel, the first-party offline dependency, and one actual baseline export. Tests distinguish fabricated conformance vectors from real worker runs. No model provider or customer account was accessed.

## Still to implement

Phase 3: contract differences, requests/httpx source adapters, dataflow and coverage. Phase 4: bounded migration planning/patching. Phase 5: independent behavioral verification of candidates. Later phases: engineer UI, GitHub, shared authentication/authorization, broader build profiles, stronger sandbox qualification, service objectives and external pilots. None is claimed by this execution release.
