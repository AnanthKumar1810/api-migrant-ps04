# Review a migration with Adaption

[Project](../../README.md) · [Approval steps](../../README.md#what-you-approve) · [Privacy](../SECURITY.md) · [OxCode workflow](#use-oxcode-for-a-development-task)

An identifier rename can change which person a request refers to. A new integer amount can also have different units. The optional advisor helps you decide what to check before preparing a patch.

| Step | Studio or the model | Developer |
| --- | --- | --- |
| Detect | Studio locates changes and Python call sites locally. | Inspect the affected operation. |
| Ask | The model receives the selected finding’s metadata once. | Check that the field names are safe to share and authorize the request. |
| Interpret | The advisor can recommend a rename review, HTTP transport review, explicit response mapping or manual review. Studio checks the answer against the allowed fields and conversions. | Verify the business meaning and units. A response suggestion can populate an editable draft. |
| Decide | Studio prepares a patch only after confirmation. | Enter a rationale for response changes, save the mapping, inspect the diff and approve the exact patch. Give separate permission to execute checks. |

Suggestions are temporary. Requesting advice leaves the saved run, patch, approval and verification untouched. A provider error leaves manual review available. The app has no automatic model fallback or retry for this action.

## Start with a hosted model

Run these commands in the local `migration-studio` directory. The base app uses the Python standard library. The optional environment below installs the official SDK for listing models and running training.

```powershell
py -3.12 -m venv .venv-adaption
$python = ".\.venv-adaption\Scripts\python.exe"
& $python -m pip install -r requirements-adaption.txt
$env:ADAPTION_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Adaption API key" -AsSecureString)).Password
& $python adaption_lab.py models
$env:ADAPTION_MODEL = Read-Host "Enter a hosted chat model ID from the list"
& $python server.py --open --port 0
```

On Linux use `python3 -m venv .venv-adaption` and `source .venv-adaption/bin/activate`, then use `python` in place of `& $python`. Set the same environment variables in the server process. Keep credentials out of project files, screenshots, chat and commits. Clear the key when finished using `Remove-Item Env:ADAPTION_API_KEY` in PowerShell or `unset ADAPTION_API_KEY` in Bash.

1. Select **Try a guided example → Nested response change**. Select **Analyze changes**.
2. Expand **Get mapping advice** on a finding. Check the provider and model. Each request may use credits. Consent to one request and select **Review this change**.
3. For the invoice example, check whether the new integer cents actually represent the legacy decimal amount. An appropriate suggestion would map `/total` to `/billing/amount_cents` with `divide_by_100`. A model may also ask for manual review.
4. **Use in draft** fills the fields and conversion. Supply your own explanation and confirmation. Validate and save before preparing or approving a patch.

The local server sends only change kind, support status, field names, response JSON paths, field types, required flags and HTTP methods as applicable. Names can be sensitive. The API key goes in the authorization header. Source, URLs, example values and review comments are excluded from this prompt. The separate OpenAI/Gemini patch review has its own disclosure.

## Prepare and train

```bash
python adaption_lab.py prepare
```

This offline command writes `.adaption/migration-review.jsonl` with 450 synthetic instruction pairs. Each has the same prompt format as the runtime and a JSON completion. There are 30 training domains and five reserved domains with 75 evaluation cases. These are template variations. Their scores measure consistency on that task and cannot establish general accuracy on external projects. The original 18 migration cases stay outside training.

With the SDK environment active, check the cost and credit balance before starting a job. The next command uses credits. It creates fresh synthetic data, uploads the training split and starts one AutoScientist iteration. It never reads a user's project or local edits to the generated JSONL.

```bash
python adaption_lab.py train --confirm-credits
python adaption_lab.py status RUN_ID
python adaption_lab.py download RUN_ID
```

Replace `RUN_ID` with the returned `id`. AutoScientist chooses the base model unless you pass `--base-model` with a supported training model. A dataset ID prints before training and the latest run summary is stored in `.adaption/latest-run.json`. After an interruption, inspect the Adaption dashboard for an existing job first. If the dataset is ready and no run started, resume with `train --dataset-id DATASET_ID --confirm-credits`. Starting again can incur new charges.

## Compare a checkpoint with the hosted model

A completed training job produces a downloadable archive. Its run ID is separate from the hosted chat model ID. Download the best checkpoint and inspect the format in `.adaption/checkpoint.tar.gz`. Serve the checkpoint with an OpenAI-compatible local chat server on `127.0.0.1:8080`. Use a compatible base model and chat template. For example, on a machine with [vLLM](https://docs.vllm.ai/en/stable/cli/serve/) and compatible hardware, choose the command matching your extracted artifact.

```bash
# Complete model
vllm serve /path/to/model --host 127.0.0.1 --port 8080 --served-model-name migration-review

# LoRA adapter, using its matching base model
vllm serve BASE_MODEL --host 127.0.0.1 --port 8080 --enable-lora --lora-modules migration-review=/path/to/adapter
```

From a separate PowerShell window with the SDK environment active, first evaluate the hosted model with its key and model ID set. Each hosted evaluation case makes one request. Start with `--limit 1` to check connectivity. Use the same limit for comparisons.

```powershell
python adaption_lab.py evaluate --limit 75 --confirm-requests
$env:ADAPTION_LOCAL_MODEL = "migration-review"
python adaption_lab.py evaluate --limit 75 --confirm-requests
python server.py --open --port 0
```

The local setting takes precedence. It sends no Adaption key to the local server. Remove it and restart Studio to switch back. Compare `.adaption/evaluation-hosted.json` and `.adaption/evaluation-local.json`. Check exact decisions including paths and conversion, correct manual referrals, and invalid responses. Free-text reasoning is excluded from exact scoring. Only enable the checkpoint for review after measuring it and inspecting exceptions.

## Use OxCode for a development task

Use a clean checkout of `feature/adaption-migration-review` without private projects or credentials. OxCode is an optional developer tool. Studio never calls it when a user reviews a migration.

```powershell
npm install -g oxcode-ai@0.12.0
oxcode login
oxcode whoami
python oxcode_review.py
python oxcode_review.py --confirm-run
git show --stat HEAD
```

The preview prints the [task](../tasks/oxcode-review.md) without launching an agent. The confirmed run asks OxCode to add an exact metadata preview, test it and make one commit. The launcher checks the branch, clean tree, commit parent, scope and tests. It leaves publishing to you. Review the actual run, commit and diff before using `git push origin feature/adaption-migration-review`. A prepared task or installed CLI alone is no evidence of an agent commit.

## Reproduce the offline checks

```bash
python -m unittest tests_adaption -v
python checks/adaption_sdk.py
python ui-tests/adaption_review_flow.py
```

The SDK check requires the optional dependencies. It checks the actual SDK's upload and training requests against simulated responses. The browser check requires Playwright and Chromium. It runs the real Studio API against a simulated local model. These checks do not measure a live model or establish prize eligibility.

[Adaption training quickstart](https://docs.adaptionlabs.ai/autoscientist-quickstart/) · [Chat API](https://docs.adaptionlabs.ai/api/resources/chat/subresources/completions/methods/create) · [OxCode CLI](https://www.oxcode.ai/docs/cli)
