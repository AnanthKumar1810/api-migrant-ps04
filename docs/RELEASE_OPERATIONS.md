# Operating the local release

## Deployment boundary

Run the controller as the local engineer, bound to 127.0.0.1 only. Register the consumer and a separate private workspace at launch. Use a patched Linux x86-64 host for consumer execution; a VM is preferred for code outside your own organization. Linux platform detection is insufficient: the isolation doctor's actual probes must pass. A container that happens to launch Python does not establish the required namespace boundary.

There is no public listener, hosted authorization, webhook or GitHub writer in this release. Do not reverse-proxy it onto the Internet. The session bearer token protects the loopback API; reviewer labels record intent and do not prove identity. Untrusted same-user processes, compromised local browser extensions and a malicious operator with the seal key are outside this threat boundary.

## Preparation and routine checks

Create the controller environment with Python 3.12 and `setup_and_test.py`. Controller and consumer wheelhouses are separate and hash locked. Ensure the registered fixture wheels are present. Run `manage.py doctor` on the qualified Linux host. The release includes no automatic network dependency resolution during verification.

For all automated release gates on an already prepared host:

```bash
CONTROLLER_PYTHON=.venv-approvals/bin/python sh ci/qualify.sh ../qualification-new
```

The output directory must be new. This runs the existing engine suites, HTTP review, security, operations and actual Linux integration suites, plus a synthetic corpus and repeated actual verifications. No unavailable isolation test is silently skipped. In the temporary qualification VM use `sh tools/vercel_private_proc.sh /vercel/controller-env/bin/python tools/qualify_release.py --output ../qualification-new`; that environment-specific wrapper requires sudo for a private outer proc mount.

Browser qualification is a separate Playwright development test, `tests_browser/check_workbench.cjs`. It is not a runtime dependency. The startup guide for Phase 6 explains its environment variables.

## Artifact custody and trust

A manifest checks archive contents, not who produced them. The CI command defaults to a detached HMAC receipt verified with a separately trusted key. Never accept a key supplied alongside an unknown archive as proof of a trusted producer. Treat a key rotation as a new trust identity; retain the old key securely if old receipts still need verification. There is no key-discovery server or automatic secret synchronization.

HMAC is symmetric: every holder can create receipts. It does not provide non-repudiation, authenticated reviewer identity, append-only audit assurance against an operator, or a hardware trust root. Do not describe these receipts as digital signatures. The semantic gate independently checks report structure, exact candidate/context/approval, complete checks and log identities; the trusted producer remains responsible for truthful execution records.

New archive publications use owner-only POSIX permissions, and new restored tree roots use mode 0700. Windows ACLs and copied/downloaded file permissions remain the operator's responsibility. Full review exports and backups contain code and logs. Keep them private and access-controlled. SARIF is a minimized static summary, not a general-purpose redaction engine. A grep or regex cannot establish that arbitrary logs contain no secrets. A pre-copy source guard rejects common environment/key filenames and private-key markers. It can produce conservative false positives and cannot find every secret; prepare a clean input. The tool does not send source, credentials, analytics or model requests to an external service. Integration outputs are files for your existing approval process.

## Recovery and retention

Only one workbench owns a workspace at a time; only one action is active. Duplicate decisions must match the current revision. Cancellation requests may take a bounded operation to finish; the cancelled action cannot publish a new approved bundle. Restart converts unfinished operations into interrupted records. Inspect the error, correct the cause and start a new analysis.

Stop the server before backup. SQLite's backup API produces a consistent journal image while the workspace lock is held. Restore validates the archive, checks SQLite consistency and requires a new destination. Restore failures may leave a partial destination; do not start it until a restore command has returned success. The source workspace is never modified or removed by restore. An old crashed workspace may receive normal interruption-recovery events when opened for backup.

Keep backups according to your organization's data retention policy. No automatic deletion occurs in this release. Retire a workspace by stopping the server, making and testing a private backup, then removing only the workspace you have explicitly selected using your ordinary file-management process. Backup manifests establish corruption detection; store backups in a trusted location. There is no claim of verified cloud backup deletion or indefinite reproduction after raw artifacts are removed.

## Incident response

| Finding | Required response |
| --- | --- |
| Unexpected VERIFIED_PATCH, changed protected file or escaped worker | Stop accepting that release, preserve evidence and investigate before another run. |
| Manifest/log/context mismatch | Block CI and handoff; preserve both copies. Do not replace hashes to make the gate pass. |
| Unknown or compromised seal key | Stop trusting its receipts; rotate through your trusted channel and reverify affected runs. |
| Repository changed after review | Start a new analysis and obtain new decisions. |
| Corrupt journal | Preserve it; use a new workspace or a tested backup. No automatic database repair is attempted. |
| Disk full / bounded archive limit | Preserve completed artifacts and choose sufficient storage. No verified result is inferred from a failed export. |

Any failure suggesting a misleading verified outcome blocks acceptance. The supplied small corpus measures only its declared cases; it does not establish production availability or a zero-defect rate.
