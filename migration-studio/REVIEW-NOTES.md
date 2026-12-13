# Migration Studio • workspace and model review

## Walkthrough

Extract the complete folder before starting. Windows builds include Python. Double-click Start.cmd and keep the console open. In the source package, run `python server.py --open --port 0` with Python 3.12 or later.

1. Try a guided example → Request field rename. Use the input checklist to return to either contract or the source.
2. Analyze changes. Use the call-site button on a finding to open that specific API change in the explorer. Inspect its source, then close the map to return to the same review.
3. Confirm the mapping and prepare a patch. Review wrapped lines in the diff and compare the proposed graph before approving.
4. Approve the exact patch, authorize the registered fixture check and inspect the results. Export the patch, evidence and activity. A custom project instead requires a maintained test plan and qualified Linux isolation.
5. For the shared-helper scenario, try the Shared payload helper example. Inspect the shared definition, callers and the proposed file list.

## Model behavior

The deterministic engine constructs the expected edits. Optional AI review receives selected finding metadata, bounded surrounding source excerpts, the confirmed replacements, recent review comments and a limited retry excerpt. It returns an explanation and ordered replacements. The server checks the list, reconstructs the files and checks exact source equality. Legacy full-file responses still require exact equality. The AI cannot expand migration coverage through this path. Excerpts can still contain sensitive information. Never send private material without authorization.

A mocked OpenAI-format comparison against a378ba6 measured serialized HTTP request body bytes on the supplied rename sample. With the unmodified sample the request shrank from 3,560 to 1,157 bytes. Appending 2,000 unrelated comment lines to the changed file increased the previous request to 97,560 bytes. The compact request stayed at 1,157 bytes. To reproduce the larger input append a newline and 2,000 repetitions of the line "# irrelevant source line for size comparison" to the end of the changed source. The test uses the default model and no feedback. These are payload measurements only. No live provider latency, accuracy or token pricing was measured.

## Qualification

At commit `7d0703d`, 172 of 180 Python tests passed in the Linux test environment. Seven isolation tests and one shared-helper workflow stopped at the same startup error. Bubblewrap tried to enable loopback, and the environment denied its `NETLINK_ROUTE` socket. The offline runner now handles that error by creating a separate network namespace with loopback down and repeating the full qualification probe.

All eight affected tests passed on rerun. The full suite passed 180/180 and then 185/185 with five additional launcher policy tests. The real Linux integration runs used Bubblewrap 0.12.0 and util-linux 2.41.5. All 23 isolation checks passed. Chromium also exercised the shared-helper flow through the local API, including separate execution consent, the original result of 1/4, the candidate result of 4/4 and three export downloads. Windows, WSL2 and live model calls were not tested in this run.

Chromium passed the registered workflow, including approval, real local fixture checks and three downloads at widths 390, 820 and 1440. Explorer checks exercised folder import, cycles, candidate comparison, impact links, source navigation, narrow-screen dismissal and controls. To repeat, start a disposable local server on port 8974 and run these from the application directory with Python Playwright and Chromium installed.

    python -m unittest discover -v
    python ui-tests/workflow.py http://127.0.0.1:8974
    python ui-tests/explorer.py http://127.0.0.1:8974

The evidence directory contains historical release records. See EXPLORER.md for the static analysis boundaries and local Ollama setup.
