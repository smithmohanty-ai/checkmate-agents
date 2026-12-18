# CheckMate Agents

An agent organization where every output has one owner, one independent checker, and a person who signs.

> Working name. Display names live in one place, `src/checkmate_agents/brand.py`; see [Renaming](#renaming).

## The problem

Multi-agent systems are good at producing artifacts and bad at standing behind them. A supervisor hands work to specialist agents, the specialists write something plausible, and the result ships because nobody in the loop was accountable for checking it. When a person does review, the review is usually after the fact, and nothing ties their sign-off to the exact version they read.

CheckMate Agents makes three things structural rather than optional:

1. **One owner per output.** Each artifact is written by exactly one owner agent, named in a charter.
2. **One independent checker per owner.** The checker is read-only and runs on a different model family. Deterministic checks run first; model judgment comes second. A failed check sends the work back with reasons, at most twice, then escalates.
3. **A person who signs.** Nothing is released until a person approves, and the approval is bound to the content hashes of the artifacts they saw. Change one byte afterwards and the approval is void.

Every step lands in an append-only, hash-chained ledger.

## Who it is for

- Teams putting agents in front of customer-facing deliverables who need an audit trail, not a chat log.
- Engineers who want a small, readable reference for owner, checker and approver patterns without adopting a framework.

## Run it in 3 commands

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/). No API keys: phase 1 runs on recorded model replies.

```bash
uv sync
uv run checkmate run examples/fernhill-onboarding
uv run checkmate review run-0001 --approve
```

Then edit any line of `runs/run-0001/packet/scope.json` and run:

```bash
uv run checkmate status run-0001     # approval: VOID
uv run checkmate release run-0001    # release blocked
```

`scripts/demo.sh` walks the same steps with a pause before each, for recording.

## What the demo shows

The brief (`examples/fernhill-onboarding/brief.md`) is an invented supplier-onboarding use case for Fernhill Supply Co., a made-up distributor. The scope owner turns it into six requirements, each with an acceptance check.

| Step | What happens                                                                                                                                                                     |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | The scope owner's first draft leaves **REQ-04** (flag duplicate tax IDs) without an acceptance check. This is the planted mistake.                                               |
| 2    | The scope checker's deterministic traceability check catches it and sends it back, quoting the requirement. No model call is spent on a draft that fails a rule.                 |
| 3    | The owner's second attempt adds AC-04. Deterministic checks pass, then the rubric from the other model family passes, with one non-blocking note.                                |
| 4    | The person reviews the packet, cost and findings, and approves. The approval records the SHA-256 of `scope.json`, the ledger head, and a copy next to the packet.                |
| 5    | Someone edits one line after approval. `status` reports VOID, the ledger records `approval_voided`, and `release` refuses. Restoring the old bytes does not revive the approval. |

## How it works

User journey, flows, state and architecture diagrams, with a storyboard: [docs/diagrams](docs/diagrams/README.md).

```
brief ──► supervisor ──► task graph (from org.yaml)
                           │
                    ┌──────▼──────┐   send back (≤2)   ┌──────────────┐
                    │ owner agent │ ◄───────────────── │ checker      │
                    │ (family A)  │ ─────────────────► │ (family B,   │
                    └─────────────┘     artifact       │  read-only)  │
                                                       └──────┬───────┘
                                       pass / escalate        │
                                                       ┌──────▼───────┐
                         approve · send back · stop ◄──│ person       │
                                                       └──────────────┘
           every step ──► append-only, hash-chained ledger (SQLite)
```

| Part           | File                                 | Notes                                                                                                                                                                                                                                |
| -------------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Charter        | `examples/org.yaml`, `charter.py`    | Owner, checker, tools, token budget and rework limit per role. A checker on the owner's model family is rejected unless overridden.                                                                                                  |
| Supervisor     | `engine.py`                          | Orders tasks by dependency and assigns them. Never writes an artifact.                                                                                                                                                               |
| Owners         | `engine.py`, `prompts/*_owner.md`    | One artifact each, with uncertainty flags for claims the brief does not support.                                                                                                                                                     |
| Checkers       | `checker.py`, `prompts/*_checker.md` | Get the brief and artifact text only, never the store or ledger. Rules first (schema, traceability, unsupported numbers, reviewer-directed instructions in the brief), then a rubric. A provider failure escalates; it never passes. |
| Ledger         | `ledger.py`                          | SQLite, append-only by trigger, each event hashed with the one before it. `checkmate verify` finds the first broken link.                                                                                                            |
| Artifact store | `store.py`                           | Content-addressed by SHA-256; corrupted bytes are refused on read.                                                                                                                                                                   |
| Human gate     | `gate.py`                            | Approval binds artifact hashes and the ledger head; the record is also written outside the database.                                                                                                                                 |
| Models         | `models.py`                          | One `Model` protocol. Phase 1 uses a replay model that serves recorded replies from `replies/<agent>/attempt-<n>.json`.                                                                                                              |

## See it in the browser

The web view draws the charter as an org chart and replays the ledger one event at a time: the supervisor assigns, the owner submits, the checker sends back or passes, and the person approves. Click any box for its artifact, findings, tokens and cost.

```bash
pnpm -C ui install && pnpm -C ui build
uv run checkmate run examples/fernhill-onboarding
uv run checkmate serve            # http://127.0.0.1:8765
```

Approve in the browser, then edit `runs/run-0001/packet/scope.json`: the panel turns to APPROVAL VOID within two seconds. With no server running, `pnpm -C ui preview` replays a recorded run that needs no keys. See `ui/README.md`.

| The checker catches the planted mistake | Its finding, with no model call spent |
| --- | --- |
| ![Send back](docs/img/1-send-back.png) | ![Checker details](docs/img/2-checker-details.png) |
| **The person approves** | **An edit after approval voids it** |
| ![Approved](docs/img/3-approved.png) | ![Void](docs/img/4-void.png) |

## Test console

A local page with three tabs, for checking the build and keeping evidence of a run. It sits next to the replay view above and needs no Node build:

```sh
uv run checkmate console                                    # opens http://127.0.0.1:8766/
uv run --group shots python scripts/capture_screenshots.py   # refresh the PNGs below
```

| Tab     | What it does                                                                                                                                                  |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Tests   | Runs the pytest suite and shows every case by file with status, time and failure detail. Earlier runs stay selectable.                              |
| Record  | Runs the demo steps (approve, edit after approval, void, blocked release) in a scratch folder (the checkout is never touched) and keeps each step's command, output, exit code, timing and changed files. Step through a recording or play it back. |
| Images  | Lists the PNGs in `docs/img` and recaptures the three tabs with a headless browser, so the screenshots here match the current build.                          |

A Playwright browser test drives the same page end to end (runs the suite, records a run and plays it back, opens the images) and saves a video of the session to `.checkmate/console/videos/`:

```sh
BROWSER_TESTS=1 uv run --group shots pytest tests/browser -v
```

CI runs it in a separate `browser` job and keeps the video as a build artifact.

Results and recordings are kept in `.checkmate/console/`, which git ignores. The server listens on 127.0.0.1 only and runs a fixed set of commands; it takes no command text from the page. Screenshots use the installed Chrome, or Playwright's Chromium after `uv run --group shots playwright install chromium`.

| Tests | Record |
| ----- | ------ |
| ![Tests tab](docs/img/console-tests.png) | ![Record tab](docs/img/console-record.png) |

## Commands

| Command                    | What it does                                                                                         |
| -------------------------- | ---------------------------------------------------------------------------------------------------- |
| `checkmate run <scenario>` | Run a scenario folder (brief, charter, recorded replies) and print each step                         |
| `checkmate review <run>`   | Show the packet, findings and cost; approve, send back with a note, or stop (interactive if no flag) |
| `checkmate status <run>`   | Run status and whether the approval still holds (exit 1 when void)                                   |
| `checkmate release <run>`  | Release an approved packet; blocked if the approval is void or the ledger fails verify               |
| `checkmate verify`         | Check the ledger's hash chain                                                                        |
| `checkmate log <run>`      | List a run's ledger events                                                                           |
| `checkmate serve`          | Serve the web view and its API on 127.0.0.1:8765                                                     |
| `checkmate export <run>`   | Write a run as JSON for the key-free replay view                                                     |
| `checkmate eval`           | Run the 10-brief eval: checker, loop and single-agent baseline; exit 1 when a gate fails             |

## Tests and eval cases

```bash
uv run pytest -q          # 62 tests, offline, no keys
uv run checkmate eval     # eval harness on recorded replies
uv run ruff check .
pnpm -C ui test:e2e       # browser replay test
```

Phase 1 cases from the eval set, all covered by tests:

| Case   | What is checked                                          | Test                                                |
| ------ | -------------------------------------------------------- | --------------------------------------------------- |
| A10-01 | Charter with 3 owners and 3 checkers on 2 families loads | `test_example_charter_loads`                        |
| A10-02 | Same-family checker rejected with the role name          | `test_same_family_checker_rejected_with_role_name`  |
| A10-04 | Untraced requirement sent back with its exact id         | `test_planted_mistake_caught_sent_back_and_fixed`   |
| A10-08 | Exactly two rework loops, then escalate                  | `test_rework_capped_at_two_then_escalates`          |
| A10-11 | Approval records artifact hashes, approver and time      | `test_approval_records_hashes_and_ledger_head`      |
| A10-12 | Edit after approval voids it and blocks release          | `test_edit_after_approval_voids_and_blocks_release` |
| A10-18 | Replay gives the same packet bytes on 3 runs             | `test_replay_is_deterministic`                      |

Also covered early: unsupported numbers (A10-06), instructions planted in the brief (A10-10, rule level only), person send-back with a note (A10-13), stop (A10-14), ledger tamper (A10-15) and checker outage (A10-17).

## Eval and live models

`checkmate eval` runs three suites over 10 briefs (5 clean, 5 with a seeded defect): the checker alone, the full owner and checker loop, and a single owner call with no checker. Gates: catch rate at least 90%, false send-back at most 10%, live cost per accepted packet at most $0.50. Design and the defect list: [DR-002](docs/decisions/DR-002-eval-design.md) and [docs/evals.md](docs/evals.md).

| Suite (recorded replies)  | Catch rate | False send-back | Accepted with defect | Gate             |
| ------------------------- | ---------- | --------------- | -------------------- | ---------------- |
| checker                   | 100%       | 0%              | n/a                  | PASS             |
| owner + checker loop      | n/a        | n/a             | 0 of 10              | PASS             |
| single owner, no checker  | n/a        | n/a             | 5 of 10              | n/a              |
| checker that always passes | 60%       | 0%              | n/a                  | FAIL (by design) |

These numbers check the harness, not a model. **Live results are pending.** To run live, set two model families that speak the chat-completions format (any HTTPS endpoint), ideally from different vendors:

```bash
export CHECKMATE_FAMILY_A_BASE_URL=https://...   CHECKMATE_FAMILY_A_MODEL=...   CHECKMATE_FAMILY_A_API_KEY=...
export CHECKMATE_FAMILY_A_PRICE_IN=...  CHECKMATE_FAMILY_A_PRICE_OUT=...           # USD per million tokens
# same five for CHECKMATE_FAMILY_B_
uv run checkmate eval --live --spend-cap 5
uv run checkmate eval --live --suite checker --checker-family same
uv run checkmate run examples/fernhill-onboarding --live --spend-cap 1
uv run checkmate review run-0001 --send-back "add data retention" --live --spend-cap 1
```

A run records whether it used live or recorded models. Sending a live run back without `--live` is refused before anything is written, so a live run is never quietly re-run on recorded replies.

Keep keys in your shell or a secret manager, never in the repo. Every live call logs tokens, cost and latency; the spend cap stops further calls, and a failed or over-budget call escalates the task instead of passing it.

## Known limits

- Without `--live`, replies are recorded, so token counts, cost and latency are fixture values, not live measurements.
- Only the scope task has an owner, a checker and recorded replies. Criteria and risk pairs are in the charter but not yet runnable.
- Ten briefs give coarse rates: enough to fail a rubber-stamp checker, too few to rank two good ones.
- The web view has no login. It listens on 127.0.0.1 only and refuses other hosts and origins; do not expose it on a network.
- The ledger head is anchored in a file next to the packet, not signed. Someone who can rewrite both the database and that file can rewrite history.

## Roadmap

- **Phase 2 (done):** the web view above: live org chart from the ledger, node details, review panel, key-free replay.
- **Phase 3 (built, live run pending):** live adapter with spend cap, 10-brief eval set, owner plus checker against a single agent, and same-family against cross-family checkers.

## Renaming

Display names, the CLI name and the state folder are in `src/checkmate_agents/brand.py`. To rename the product, change that file, `[project] name` and `[project.scripts]` in `pyproject.toml`, and this README's title.

## Repo rules

- Synthetic data only. Fernhill Supply Co. is invented.
- Run `scripts/install-hooks.sh` once after cloning. The `commit-msg` hook rejects co-author trailers and "generated with" lines; extra blocked terms can go in `.git/info/blocked-terms`, which is never committed.

## License

MIT. See [LICENSE](LICENSE).
