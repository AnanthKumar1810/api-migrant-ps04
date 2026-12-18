# API Migrant · Two-minute demo

Use only synthetic examples. In advance, clone the Winter branch using [the local instructions](README.md#run-locally), open a terminal in `migration-studio` and keep optional model assistance disabled. Use a clean, private state directory for the recording.

| Time | Show | Narration |
|---|---|---|
| 0–15 s | Start on Payment units. Pause on ₹5,000 and ₹50. | “You sent five thousand rupees. The API says success. So why did only fifty arrive? The field still takes an integer. The new API reads it in paise.” |
| 15–30 s | Confirm the conversion. Show the wire value. Edit the input to clear approval. | “API Migrant asks me to confirm the change. Five hundred thousand paise puts the right amount on the ledger. Change the input and the replay asks again.” |
| 30–50 s | Open Run locally. Switch to the terminal, run `python server.py --open --port 0` and show the local address and storage notice. | “Would I paste company code into a public demo? I use examples here. For private code I start Local Studio on my machine. It saves runs on disk, so I protect that folder and leave optional AI off.” |
| 50–63 s | Return to the public demo. Open Explore 3D Code City, rotate the map and select `models/query_utils.py`. Close the dialog. | “This earlier Django snapshot shows fourteen files importing one module. Imports tell me where to look. How do I know which caller actually breaks?” |
| 63–81 s | Select Invoice, trace Shared helper, then Call site. Show Ada’s failing quote and both 6/6 cards. | “Only the invoice needs a new name. Editing the helper breaks Ada’s quote. The call-site fix passes. So does the adapter, but our policy blocks the new function.” |
| 81–97 s | Show Missed and Caught. Download the invoice ledger, then switch to Shipping. | “The test caught an amount error but missed a renamed key. The ledger records what we checked. Here is the same problem in shipping. Renaming the port breaks the preview.” |
| 97–110 s | Show a fresh terminal run of `python tournament.py` and the completed regression suite. | “The browser replays recorded evidence. These Python commands reproduce it. We check supported payloads without importing the supplied client.” |
| 110–120 s | Show the Winter comparison link and public URL. | “Winter adds payment replay and competing patches to my earlier migration tool. Fix the right API call and prove what didn’t break.” |
