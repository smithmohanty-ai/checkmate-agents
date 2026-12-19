# CheckMate

A run turns a brief into approved artifacts. Every artifact has one owner, an independent checker and a person, and release follows the approval of exact content.

## Parties

**Owner**:
The one agent named in the charter as the writer of an artifact.
_Avoid_: author, maker, worker

**Checker**:
A read-only agent on a different model family from the owner that passes, sends back or escalates an artifact. It never edits.
_Avoid_: reviewer, critic, judge

**Person**:
The human who approves, sends back with a note, or stops a run.
_Avoid_: user, approver, operator, human-in-the-loop

## Work

**Charter**:
The declaration of roles, owners, checkers and model families for a scenario.
_Avoid_: org file, config, team

**Brief**:
The request a run starts from: the scope a customer asked for.
_Avoid_: prompt, input, ticket

**Run**:
One pass of a scenario from brief to release or stop, recorded in the ledger.
_Avoid_: job, session, execution

**Task**:
The work of producing one artifact within a run.
_Avoid_: step, job

**Artifact**:
A deliverable an owner writes, identified by its content hash.
_Avoid_: output, document, file

**Packet**:
The set of artifacts a run releases together.
_Avoid_: bundle, deliverable set

## Outcomes

**Send-back**:
A checker or person returning an artifact to its owner with reasons.
_Avoid_: rejection, retry, bounce

**Rework round**:
One owner revision after a checker send-back. Capped per task; past the cap the task escalates. A person's send-back starts a fresh allowance, because the note changes the brief.
_Avoid_: loop, iteration, retry

**Escalation**:
Handing a task to the person because the checker cannot settle it or the rework cap is reached.
_Avoid_: fallback, handoff

**Approval**:
The person's sign-off on the exact content hashes of a packet. Any later edit voids it.
_Avoid_: sign-off, acceptance, OK

**Release**:
Letting an approved packet leave the run. Refused unless the approval matches the current hashes.
_Avoid_: ship, publish, deliver

## Measuring

**Seeded defect**:
A known flaw planted in an eval brief so a checker's catch rate can be measured.
_Avoid_: bug, trap, injected error

**Rubber-stamp checker**:
A checker that passes everything; the eval gate exists to fail it.
_Avoid_: lazy checker, yes-man
