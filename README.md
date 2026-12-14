<div align="center">

<img src="docs/img/api-migrant.svg" width="88" height="88" alt="API Migrant logo" />

# API Migrant

**Fix the right API call.**

Trace a breaking API change to the Python request it affects, review the patch and check that it works.

[**Open the live site**](https://api-migrant-ps04.vercel.app/) · [**Watch Demo Video**](https://d2ol7oe51mr4n9.cloudfront.net/user_3NRd8dAF5ZwQvHFYvBEHRSv2HQe/7a200d65-b750-4d2d-a215-771ba4232211.mp4) · [How it works](#how-it-works) · [Documentation](#more)

Choose **Try invoice sample** to start. No sign-up, installation or API key required.

<br />

<img src="docs/img/landing.png" alt="Migration Studio showing the two API contracts, Python source inputs and the 3D Codebase Explorer" width="860" />

</div>

---

## The problem

Your invoice test passes, but the billing API rejects the invoice. The test checked the customer’s name and the amount. It missed a change in what the API calls that name.

The API now expects `customer_display_name`. Search the project for `customer_name` and you find it twice.

- A shared helper uses it to build the invoice request.
- An unrelated dictionary uses it for an internal label.

Replacing both changes the internal label too. Editing the helper could affect every other caller. The hard part is finding **which request needs to change** and proving the other calls still work.

## What API Migrant does for you

- **Finds what changed.** Compare the old and new OpenAPI contracts to see which requests need attention.
- **Traces the request.** Follow a field from a Python helper to the HTTP call that sends it.
- **Shows what else could be affected.** Explore imports in 3D and see which files are worth checking before you edit a shared module.
- **Prepares a focused patch.** Review the exact lines that would change and the evidence behind them.
- **Gives you files for review.** Download the approved patch and a report to use in your pull request. Your original files stay untouched.

## Why this approach works

In the [invoice example](GUIDE.md#one-rename-two-matching-keys), API Migrant changes only the request sent to `POST /invoices`. It keeps the amount, the shared helper and the internal label intact. The trade-off is a small duplicate dictionary at the call site.

In a [recorded local run](migration-studio/evidence/v1-6-shared-helper-review.json), the original client passed **1 of 4 checks**. The patched client passed **4 of 4** against the same tests. Those results cover this example only.

## Responsible AI by design

- **You can see what the agent did.** The [Sample agent](https://api-migrant-ps04.vercel.app/#samples) matches your request to one of four prepared examples and shows its plan and checks. The **Migration** page analyzes the files you select from scratch.
- **Missing information stops the edit.** If the API requires a region and the client has no source for it, the agent asks for input.
- **You control approval.** A model can suggest a mapping. Only you can confirm its meaning, approve a patch and authorize a local test run.
- **Checks run independently of the model.** The browser rebuilds the approved patch and checks that the Python compiles. Local tests check how the application behaves.

## How it works

1. **Load** the [invoice sample](https://api-migrant-ps04.vercel.app/) or select two OpenAPI contracts and your Python files. Choose **Analyze changes**.
2. **Review** the affected request. Confirm that the old and new fields mean the same thing, then prepare the patch.
3. **Approve** the exact diff and run static checks. Look for the change in `client.py` while `payloads.py` stays untouched.
4. **Export** the patch and evidence. Run behavior tests locally before applying the change.

Want to see when the agent stops? [Run all eight demo tests](https://api-migrant-ps04.vercel.app/#tests) and open **Missing business value**.

## Scope

API Migrant supports OpenAPI 3.0 JSON and focused Python projects of up to 30 files and 256,000 bytes. The public 3D map uses a separate read-only snapshot of Django’s database package so you can [explore 115 files](GUIDE.md#explore-in-3d) without uploading code.

**Migration Studio** is the full local interface. It requires Python 3.12 or newer. Running custom tests requires a supported Linux or WSL2 environment that passes isolation checks.

## More

[Run locally](GUIDE.md#run-locally) · [Try the sample agent](GUIDE.md#try-a-plain-language-request) · [Architecture](migration-studio/ARCHITECTURE.md) · [Supported changes](migration-studio/SUPPORT.md) · [Results and timings](GUIDE.md#results) · [Contributing](GUIDE.md#contributing) · [MIT License](LICENSE)

Built for **Edvinci AI Hackathon 2026 · PS-04 Open Innovation** using the earlier API Migration Agent. [Project history and post-deadline updates](GUIDE.md#project-history)
