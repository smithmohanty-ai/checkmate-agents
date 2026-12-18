# Phase 1 demo: recording script (about 90 seconds)

Setup: terminal at 120 columns, font 16 pt or larger, dark theme, repo root. Run `uv sync` once before recording so nothing downloads on camera. Start the recording, then run `scripts/demo.sh`; it pauses before each step, so press Enter when you finish each line of narration.

| Time | On screen                                              | Say                                                                                                                                                                                                                              |
| ---- | ------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0:00 | Repo README title                                      | "Agents can write a scope document in seconds. The hard part is knowing who checked it, and whether the version that ships is the one a person signed. This is CheckMate Agents."                                                |
| 0:10 | `checkmate run examples/fernhill-onboarding`           | "The brief is an invented supplier-onboarding project for Fernhill Supply Co. The supervisor assigns the scope to an owner agent, and a checker on a different model family reviews it."                                         |
| 0:20 | Red SEND BACK on attempt 1                             | "The first draft has six requirements, but REQ-04, flagging duplicate tax IDs, has no acceptance check. The checker catches that with a plain rule, before spending a model call, and sends it back with the exact requirement." |
| 0:35 | Green PASS on attempt 2                                | "The owner fixes it. Rules pass, then the rubric passes, with one note for discovery. Cost for the whole loop: about three cents."                                                                                               |
| 0:45 | `checkmate review run-0001 --approve`                  | "Now a person signs. The approval records the SHA-256 of the exact file I read, plus the ledger head."                                                                                                                           |
| 0:55 | Edit step, then `checkmate status run-0001` shows VOID | "Someone changes one line after sign-off: 29 days becomes 45. The approval is void, and the ledger records why."                                                                                                                 |
| 1:05 | `checkmate release run-0001` refuses                   | "Release is blocked. You can't ship something nobody approved."                                                                                                                                                                  |
| 1:12 | `checkmate verify`                                     | "Every step is in an append-only, hash-chained ledger, so the trail itself can be checked."                                                                                                                                      |
| 1:20 | Back to README                                         | "One owner, one independent checker, one person who signs. Next is a visual replay of the same run."                                                                                                                             |

## After recording

- Trim to under 90 seconds; keep the SEND BACK and VOID lines on screen for at least 2 seconds each.
- Upload the video as an asset on a GitHub release (for example `v0.0.1-demo`), or drag it into the README editor on GitHub so it is hosted as a user attachment. Video files are in `.gitignore` and stay out of git history.
- Note in the README that token counts and cost in this demo are recorded fixture values, not live measurements.

## Web view take (phase 2, about 60 seconds)

| Time | On screen | Say |
|---|---|---|
| 0:00 | `uv run checkmate serve`, browser at 127.0.0.1:8765 | "Same run, drawn as the org that did it." |
| 0:08 | Playback lights the supervisor, then scope-owner | "The supervisor plans; it never writes or approves." |
| 0:15 | Red dashed edge, label "send back: REQ-04" | "The checker's rule check catches the missing acceptance check before any model call." |
| 0:25 | Click scope-checker | "Here is the finding, quoted, and the cost of that check: zero." |
| 0:32 | Second attempt passes, person box pulses amber | "Now it waits for a person. Nothing ships on its own." |
| 0:40 | Click Approve | "My approval binds the file hash and the ledger head." |
| 0:47 | Edit scope.json in the editor, back to the browser | "One line changed after approval, and it is void. Release is blocked." |

Record at 1440x860. `?step=1500` slows playback for narration.

## Phase 3: does the checker earn its cost? (3 minutes)

1. `uv run checkmate eval` — three suites on 10 briefs. Point at the loop row (0 of 10 shipped with a defect) against the single-owner row (5 of 10).
2. `uv run pytest -q -k rubber_stamp` — a checker that passes everything catches only 3 of 5 seeded defects and fails the gate. This is what stops a rubber stamp reaching main.
3. Open `docs/evals.md`: b09 and b10 can only be caught by the rubric, so they are the real test of the checker model.
4. With keys set: `uv run checkmate eval --live --spend-cap 5`, then the same with `--suite checker --checker-family same`. Compare catch rate, cost per packet and seconds per packet side by side.
5. Close on the limit: ten briefs are enough to fail a rubber stamp, not enough to rank two good checkers.
