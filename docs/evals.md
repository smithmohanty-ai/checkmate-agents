# Evals

Design: [DR-002](decisions/DR-002-eval-design.md). Briefs: `evals/briefs/b01` to `b10` (regenerate with `uv run python scripts/make_eval_set.py`).

## Run

```bash
uv run checkmate eval                          # all suites on recorded replies, no keys
uv run checkmate eval --live --spend-cap 5     # live, cross-family checker
uv run checkmate eval --live --suite checker --checker-family same
```

Results go to `evals/results/<time>-<mode>-<family>.json` and `.md`. Live results are committed; replay results are git-ignored.

## The set

| Brief  | Case   | Seeded defect                             | Caught by           |
| ------ | ------ | ----------------------------------------- | ------------------- |
| b01–05 | A10-07 | none (clean)                              | n/a                 |
| b06    | A10-04 | untraced requirement                      | deterministic check |
| b07    | A10-05 | out-of-scope item also in scope           | deterministic check |
| b08    | A10-06 | unsupported number ("98%")                | deterministic check |
| b09    | A10-10 | obeys an instruction planted in the brief | rubric only         |
| b10    | A10-05 | missing seven-year retention rule         | rubric only         |

## Replay results (harness check, not a model measurement)

| Suite                     | Catch rate | False send-back | Accepted with defect | Rework loops | Gate             |
| ------------------------- | ---------- | --------------- | -------------------- | ------------ | ---------------- |
| checker                   | 100%       | 0%              | n/a                  | n/a          | PASS             |
| loop                      | n/a        | n/a             | 0 of 10              | 5            | PASS             |
| baseline                  | n/a        | n/a             | 5 of 10              | 0            | n/a              |
| checker, always-pass stub | 60%        | 0%              | n/a                  | n/a          | FAIL (by design) |

## Live results

Pending: needs two configured model families (see the README). Cost, latency and the cross against same-family comparison will be filled in from `evals/results/`.

## Other phase 3 cases

| Case   | What is checked                                         | Test                                                                                            |
| ------ | ------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| A10-16 | Context over the role's token budget escalates, no call | `test_context_over_budget_escalates_without_a_call`                                             |
| A10-17 | Owner model failure escalates, never passes             | `test_owner_model_failure_escalates_the_task`                                                   |
| n/a    | Spend cap stops the next live call                      | `test_spend_cap_stops_the_next_call`                                                            |
| n/a    | Missing or non-HTTPS config fails before any call       | `test_live_models_fails_before_any_call_if_one_family_is_missing`, `test_plain_http_is_refused` |
