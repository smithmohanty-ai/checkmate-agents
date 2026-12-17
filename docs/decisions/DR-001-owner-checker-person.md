# DR-001: Every output needs an owner, an independent checker and a person

- Status: accepted
- Date: 2026-12-17

## Context

When several agents cooperate on a deliverable, mistakes are rarely caught by the agent that made them. A model asked to review its own work tends to agree with itself, and a reviewer that shares the author's model family tends to share its blind spots. Human review, when it happens, is often decoupled from the exact text that ships: a person reads draft 3 and draft 4 goes out.

## Decision

Every artifact in a run has three named parties:

1. **Owner**: the one agent that writes it. Ownership is declared in the charter (`org.yaml`), so there is never a question of who produced a given artifact.
2. **Checker**: a read-only agent on a different model family. It runs deterministic checks first (schema, traceability, unsupported numbers), then a rubric. It can pass, send back with reasons, or escalate. It cannot edit the artifact.
3. **Person**: approves, sends back with a note, or stops. Approval records the content hash of every artifact approved. Any later change voids it.

The owner/checker loop is capped at two rework rounds. After that the task escalates to the person instead of looping.

## Consequences

- Each artifact costs at least two model calls. The cost is measured per accepted packet and reported against a single-agent baseline, so the trade-off is visible rather than assumed.
- A checker that always passes is a real risk. The eval set seeds known defects and reports catch rate alongside false send-back rate, so a rubber-stamp checker fails CI.
- Approvals are cheap to void and cheap to re-grant, which is the point: release follows the hash, not the conversation.
