# Web view

A React Flow view of one run: the org chart from the charter, each owner and checker
lighting up as the ledger records their work, and the review gate.

| Mode | How | What you can do |
|---|---|---|
| Live | `uv run checkmate serve` then open http://127.0.0.1:8765 | Watch, then approve, send back, stop or release |
| Replay | `pnpm -C ui preview` (no server, no keys) | Step through `public/replays/fernhill-run.json` |

Build once with `pnpm -C ui install && pnpm -C ui build`. `checkmate serve` serves `ui/dist`.
Add `?step=400` to change playback speed (ms per event), `?run=run-0002` to pick a run, or
`?replay=<file>` to load another export made with `checkmate export <run> --out <file>`.

Tests: `pnpm -C ui test:e2e` replays the recording in a browser and checks the send-back,
the checker's findings, the approval and the void. Set `SHOTS=<folder>` to save screenshots.

The API answers only on 127.0.0.1 or localhost, rejects other origins, and accepts JSON posts only.
