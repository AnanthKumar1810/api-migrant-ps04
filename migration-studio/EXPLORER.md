# Optional Codebase Explorer

This development branch extends Migration Studio 1.6. Use Python 3.12 or newer and run `python server.py --open --port 0` from migration-studio. Existing downloadable 1.6 binaries do not contain this change.

1. Add a Python folder or try the shared payload example. Folder import replaces the draft source list, preserves relative paths and includes Python files in subfolders. Select a small application folder without credentials or virtual environments. The original 30 file / 256 KB limit still applies.
2. Open **Explore codebase** before analysis for repository mode. After **Analyze changes**, open it on Impact to link findings to source. Inputs always represents the editable draft.
3. Select a building or use the file menu. Drag to rotate, shift-drag to pan, scroll to zoom, double-click to enlarge. Districts aggregates folder counts. Filter by operation, direction, reference type and hop depth. Click a line to read the grouped references. Reset clears the view.
4. Inspect Overview, Connections, Impact and Source. Trace starts at a symbol's line range and follows file references breadth first. Search ranks filenames before text. Questions about callers, impact, tests or shared modules use keyword rules.
5. Prepare a candidate in the normal workflow. Preview patch recomputes proposed edges while keeping baseline paths and findings visible. Compare caller exposure estimates the cost of changing the helper. It does not generate alternative patches. Replay shows recorded actions over today's snapshot.
6. Save a test plan to include its separate test files. Test observation reports execution only. Even reaching the selected HTTP call line cannot guarantee the payload is correct. Inspect actual assertions. Close the explorer to return without modifying workflow state.

## Interpretation

The canvas projects 3D coordinates onto a 2D surface. Width encodes a capped symbol count, floors show up to eight divisions, height scales logarithmically with lines. Colours depend on the selected mode. Direct means a migration finding has a usage, not that every use is broken. Callers are potential effects. Unmatched and unknown do not establish safety. Imported return values or arguments are labelled value, not a proof of end-to-end data flow. Dynamic dispatch, packages outside the supplied files, nested scopes, re-exports, runtime mutations and ambiguous names can lead to gaps or false edges. Graphs never authorize edits.

POST /api/explorer validates Python snapshots without importing them. Draft summaries use declarations and docstrings. Optional local summaries require MIGRATION_EXPLORER_OLLAMA set to a configured model name before server startup, plus a per-file click. Up to 16 KB of source is sent to the loopback Ollama service. Configure an offline model and check the service's privacy settings. Up to 24 responses and their source keys stay in process memory until eviction or restart. No Ollama request is required for browsing.

## Development checks

Run `python -m unittest discover -v`. For UI tests start a disposable server with `python server.py --port 8931 --state-dir .state-explorer-test`. In a second terminal run `python ui-tests/explorer.py http://127.0.0.1:8931` with Playwright and Chromium available. Two optional extra arguments specify output PNG paths. See ui-tests/README.md for the original DOM suite. A qualified Linux environment or WSL2 Ubuntu remains necessary for isolated custom checks. Keep all isolation checks enabled.
