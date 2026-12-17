# CheckMate Agents: flows and architecture

![Storyboard: brief, draft, check, approve, tampered](../img/storyboard.png)

The storyboard is the short version. The diagrams below are the long one; they render on GitHub as Mermaid.

## 1. User journey

Who does what, from brief to release, and what each person can judge at their step.

```mermaid
journey
  title From brief to a release a person stands behind
  section Set up
    Write the Fernhill onboarding brief: 4: Delivery lead
    Name owner and checker per role in org.yaml: 4: Delivery lead
    Run the scenario with checkmate run: 4: Delivery lead
  section Build and check
    Supervisor assigns the scope task: 5: Supervisor
    Owner drafts scope.json: 3: Owner agent
    Checker sends it back, REQ-04 has no acceptance check: 2: Checker agent
    Owner adds AC-04, checker passes with one note: 4: Owner agent, Checker agent
    Supervisor exports the packet for review: 4: Supervisor
  section Sign
    Read packet, findings and cost: 4: Reviewer
    Approve, bound to artifact hashes and ledger head: 5: Reviewer
  section After
    Someone edits the exported scope.json: 1: Anyone
    status shows approval VOID: 5: Reviewer
    release is refused, the packet goes back for a fresh review: 5: Reviewer
```

## 2. Review flow

```mermaid
flowchart TD
  A(["Scenario: brief, charter,<br/>recorded replies"]) --> B["Validate charter, order<br/>tasks by dependency"]
  B --> C[Owner writes artifact]
  C --> D{"Rule checks pass?<br/>schema, traceability,<br/>unsupported percentages"}
  D -- no --> E{"Reworks used below<br/>this role's rework_limit?<br/>2 in Fernhill"}
  E -- "yes: brief + blocking findings" --> C
  E -- no --> X[["Task escalated"]]
  D -- yes --> F{"Rubric from the<br/>other model family"}
  F -- send back --> E
  F -- "escalate: outage or<br/>invalid reply" --> X
  F -- pass --> P["Task passed"]
  P --> G["All tasks done: export packet,<br/>append awaiting_review"]
  X --> G
  G --> H{Person decides}
  H -- send back with note --> C
  H -- stop --> S([Run stopped])
  H -- approve --> K{"Packet bytes match<br/>what the checker judged?"}
  K -- no --> KR([Approval refused])
  K -- yes --> I["approved event +<br/>runs/run-id/approval.json"]
  I --> RL{"release: approval<br/>still valid?"}
  RL -- "no: file changed, record<br/>missing or hash mismatch" --> V(["approval_voided,<br/>release blocked"])
  RL -- yes --> LV{"Ledger verifies?"}
  LV -- no --> LB([Release blocked])
  LV -- yes --> R([released])
```

An escalated task still reaches the person; the approval records `checker_passed: false` for it.

## 3. State

Task status and run status are tracked separately; both are folded from ledger events.

```mermaid
stateDiagram-v2
  direction LR
  state "Task status" as T {
    [*] --> assigned: run_started
    assigned --> checking: owner_submitted
    checking --> sent_back: task_sent_back
    sent_back --> checking: owner_submitted
    checking --> passed: task_passed
    checking --> escalated: task_escalated
  }
```

```mermaid
stateDiagram-v2
  state "awaiting review" as awaiting
  state "approval void" as void
  [*] --> running: run_started
  running --> awaiting: awaiting_review
  awaiting --> approved: approved
  approved --> void: approval_voided
  released --> void: approval_voided on a later check
  approved --> released: released
  awaiting --> running: sent_back_by_person
  approved --> running: sent_back_by_person
  void --> running: sent_back_by_person
  running --> stopped: stopped
  awaiting --> stopped: stopped
  approved --> stopped: stopped
  void --> stopped: stopped
  stopped --> [*]
```

`approval_voided` is recorded when an approved file changes or goes missing, the approval record is missing, or the ledger no longer matches it. Restoring the old bytes does not revive the approval.

## 4. System architecture

```mermaid
flowchart TB
  subgraph CLI["CLI: checkmate"]
    c_run[run]
    c_review[review]
    c_status[status]
    c_release[release]
    c_verify["verify, log"]
    c_export[export]
    c_serve[serve]
  end

  subgraph Core["Core: src/checkmate_agents"]
    charter["charter.py<br/>roles, model families,<br/>rework limit, token budget"]
    engine["engine.py<br/>supervisor, owners,<br/>rework loop, packet export"]
    artifacts["artifacts.py<br/>parse and render replies"]
    checker["checker.py<br/>rules first, rubric second"]
    models["models.py<br/>Model protocol,<br/>replay model"]
    gate["gate.py<br/>approve, send back,<br/>stop, release, status"]
    state["state.py<br/>run state from events"]
  end

  subgraph Storage["Local storage"]
    ledger[("ledger.py SQLite<br/>append-only,<br/>hash-chained")]
    store[("store.py<br/>content-addressed,<br/>SHA-256")]
    packet[/"runs/run-id/packet/"/]
    anchor[/"runs/run-id/approval.json"/]
  end

  subgraph Web["Web view: ui/"]
    api["api.py<br/>127.0.0.1 only,<br/>host and origin checks"]
    react["React + React Flow<br/>org chart, replay,<br/>review panel"]
    replay[/"recorded run JSON<br/>key-free replay"/]
  end

  c_run --> engine
  c_review --> gate
  c_review --> state
  c_status --> gate
  c_release --> gate
  c_verify --> ledger
  c_export --> api
  c_serve --> api
  charter --> engine
  engine --> models
  engine --> artifacts
  engine --> checker
  checker -. "brief + artifact text only" .-> models
  engine --> store
  engine --> ledger
  engine --> packet
  gate --> packet
  gate --> anchor
  gate --> ledger
  state --> ledger
  api --> state
  api --> gate
  api --> store
  react -- "live run: poll every 1.5 s,<br/>POST decisions" --> api
  replay --> react
```

## 5. One run, step by step

```mermaid
sequenceDiagram
  autonumber
  actor P as Reviewer
  participant S as Supervisor (engine)
  participant O as Scope owner (family A)
  participant C as Scope checker (family B)
  participant St as Artifact store
  participant L as Ledger
  participant G as Gate

  S->>St: store brief
  S->>L: run_started, task_assigned(scope)
  S->>O: brief
  O-->>S: reply, attempt 1
  S->>St: parse, render, save by hash
  S->>L: owner_submitted(hash)
  S->>C: brief + artifact text
  C-->>S: rule fail, REQ-04 has no acceptance check
  S->>L: checker_verdict(findings), task_sent_back
  S->>O: brief + blocking finding
  O-->>S: reply, attempt 2
  S->>St: save by hash
  S->>L: owner_submitted(hash)
  S->>C: brief + artifact text
  C-->>S: rules pass, rubric pass with one note
  S->>L: checker_verdict, task_passed
  S->>S: export packet/scope.json
  S->>L: awaiting_review(packet hashes)
  P->>G: approve
  G->>G: rehash packet, must match
  G->>L: approved(approver, hashes, ledger head)
  G->>G: write approval.json
  Note over P,G: Later, one line of the exported scope.json changes
  P->>G: status
  G->>L: approval_voided
  G-->>P: VOID
  P->>G: release
  G-->>P: refused, approval is VOID
```

## 6. Ledger integrity

```mermaid
flowchart LR
  e1["event 1<br/>prev = 64 zeroes"] --> e2["event 2<br/>hash = SHA-256 of prev_hash,<br/>a separator and the event body"] --> e3["event n<br/>same rule"]
  e3 --> ap[/"approval.json keeps the<br/>ledger head before approval<br/>and the approval event hash"/]
  t["UPDATE or DELETE"] -. refused by trigger .-> e2
```

One chain for the whole workspace. The event body is `seq`, `ts`, `run_id`, `task`, `attempt`, `kind` and the canonical payload JSON. `checkmate verify` checks sequence, links and hashes. On its own it cannot tell that the tail was cut; the approval check compares against `approval.json`, which can (see Known limits in the README).
