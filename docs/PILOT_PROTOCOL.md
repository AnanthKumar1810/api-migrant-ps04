# Real-engineer pilot: ready, not yet conducted

The delivered pilot status is NOT_STARTED with zero observations. Automated test labels and synthetic timing fixtures are not participants. The collector records operator-supplied observations and cannot independently authenticate identity or consent. Do not convert a test fixture into a product metric.

## One task, measured honestly

Recruit three to five consenting engineers who maintain Python API integrations. Give them a fresh release extraction and its startup guide. Ask each to analyze the supplied migration, identify the affected usage, review both decisions, obtain actual Linux verification, explain the original/new failure versus candidate/new success, export evidence, and locate a failed or interrupted run. Initially use the supplied synthetic invoice fixture, not a confidential production repository.

Do not coach their choices during the independent attempt. Record where they stop or ask for help. After the attempt, explain the code and repeat only as a separately labelled assisted exercise. Keep independent and assisted measurements separate in the study notes; the current collector summarizes one declared task per participant/export pair.

Obtain consent before observation and before recording any screen/audio. Screen/audio recording is optional and is not implemented by the tool. Use pseudonyms such as `engineer-a`; keep any contact/consent records separately in your controlled study records. The collector deliberately rejects extra fields such as emails and personal names.

Measure task completion, elapsed seconds, correction count, clarity rating (1 to 5), and failure categories. Define a correction as an incorrect decision or command the participant changes after feedback; write that definition in the facilitator notes before the first participant. Preserve failed attempts, not only successful exports. Do not describe elapsed time as improvement without a matched baseline task.

## Record an observation

Create a JSON file after the actual attempt. The schema is:

```json
{
  "schema_version": "0.8",
  "participant_alias": "engineer-a",
  "consent_recorded": true,
  "review_archive_sha256": "REPLACE_WITH_SHA256_OF_ACTUAL_REVIEW_ZIP",
  "task_completed": true,
  "elapsed_seconds": 900,
  "corrections": 1,
  "clarity_rating": 4,
  "failure_categories": ["mapping"]
}
```

**The values above illustrate the shape only. They are not collected results and must be replaced.** The allowed categories are setup, analysis, mapping, candidate, verification, export, recovery and other. Use an integer duration of 1 through 86400 seconds. For an unsuccessful task without an export, set `task_completed` to false and `review_archive_sha256` to null; omit `--archive` when recording.

For a completed task, obtain its ZIP digest using your ordinary SHA-256 tool. The recorder checks it against the actual semantically valid review archive. It does not independently verify the human timing or consent assertion.

```powershell
$py = ".\.venv-approvals\Scripts\python.exe"
& $py manage.py release pilot-record --observation C:\pilot\observed-a.json --archive C:\pilot\review-a.zip --output C:\pilot\accepted-a.json
& $py manage.py release pilot-report --records C:\pilot\accepted-a.json C:\pilot\accepted-b.json --output C:\pilot\summary.json
```

The collector refuses duplicate participant/export pairs. A failed no-export attempt uses the null pair; keep multiple attempts for that participant in separate study datasets with documented task identities rather than inflating the current summary. All reports are explicitly self-reported observations.

## Acceptance and stopping rules

Every participant must distinguish a candidate approval from executed verification, and must understand that the verified result covers declared cases. An instance of misleading green success blocks release acceptance and requires investigation. Investigate repeated setup or review confusion before calling the workflow usable without its author.

Record both successful and failed attempts, facilitator assistance, participant experience, host environment and tool version in private study notes. Report the raw sample size and limitations. Three to five engineers provide formative feedback, not a statistically representative productivity or safety claim.

After observations exist, prioritize confirmed failures, implement fixes, and rerun the same held-out tasks on a new release. Until that work actually occurs, Phase 8's real-engineer evidence gate remains open.
