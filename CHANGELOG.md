# Changelog

## Unreleased

### Added

- `checkmate eval`: checker, loop and single-agent baseline suites over a 10-brief eval set with seeded defects; gates on catch rate, false send-back rate and cost per packet.
- `--live` for `run` and `eval`: a chat-completions adapter configured from `CHECKMATE_FAMILY_*` variables, with a per-command spend cap and per-call token, cost and latency logging.
- `--checker-family same` to compare a same-family checker against the cross-family default.
- Deterministic `CONTRADICTORY_SCOPE` check.
- DR-002 on eval design; `docs/evals.md`.
- `review --send-back ... --live --spend-cap`: rerun a live run's task on live models.

### Changed

- A run records whether it used recorded or live models (`roster.py` builds the family-to-model map for run, send-back and eval). Sending a live run back without live models is refused before anything is written; previously it re-ran on recorded replies with no spend cap.
- A person's send-back starts a fresh set of rework rounds (now covered by a test).
- An owner call over the role's token budget, or an owner model failure, now escalates the task instead of raising.
- The checker refuses a request over its token budget before calling the model.

## Phase 2

- Web view: live org chart from the ledger, review panel, key-free replay. Test console.

## Phase 1

- Owner, checker and person loop on recorded replies; hash-chained ledger; approval voided by edits.
