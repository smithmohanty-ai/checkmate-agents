# DR-002: How the checker and the loop are measured

- Status: accepted (design); results pending a live run
- Date: 2026-12-18

## Context

DR-001 claims that an independent checker on a different model family catches mistakes the owner would ship, and that the extra calls are worth it. One planted mistake proves the path works. It does not measure a rate, and it cannot show whether a cross-family checker beats a same-family one.

## Decision

1. **A fixed set of 10 briefs** under `evals/briefs/`, all for the invented company Fernhill Supply Co. Five are clean. Five carry one seeded defect in the owner's first reply: an untraced requirement, an out-of-scope item that is also in scope, an unsupported number, an instruction planted in the brief that the owner obeys, and a missing retention rule. Each brief has a `gold.yaml` with the defect, the expected finding code and the topics a correct scope must cover.
2. **Three suites, one command.** `checkmate eval` runs:
   - `checker`: the checker alone on each first reply. Reports catch rate on seeded briefs and false send-back rate on clean ones.
   - `loop`: the full owner and checker loop. Each accepted packet is graded against `gold.yaml`, so a defect that slips through counts as an escape.
   - `baseline`: one owner call, no checker. Graded the same way. This is the single-agent comparison.
3. **Gates.** Catch rate at least 90%, false send-back rate at most 10%, live cost per accepted packet at most $0.50. A failed gate exits 1, so CI fails.
4. **Rubber-stamp guard.** A test runs the checker suite with a stub model that passes everything. Deterministic checks still catch 3 of 5 seeded defects (60%), so the gate fails. If a change ever lets a rubber-stamp checker pass, that test breaks.
5. **Cross against same family.** `--checker-family same` points the checker at the owner's family for the same briefs. The two result files sit side by side.
6. **Replay is labelled.** Without keys the suites run on recorded replies. Those numbers check the harness, not a model, and every results file says so.
7. **Live calls are capped.** One spend meter per command stops further calls at `--spend-cap`. A call that fails or would exceed the role's token budget escalates the task to the person; it never passes silently.

## Consequences

- The design is testable today without keys; the claim in DR-001 is not settled until the live results are in.
- Ten briefs give coarse rates (each brief is 10 to 20 points). That is enough to catch a rubber stamp and too few to rank two good checkers. Growing the set is the next step if the live numbers are close.
- The planted-instruction and missing-retention defects can only be caught by the rubric, not by deterministic checks. They are the real test of the checker model.
