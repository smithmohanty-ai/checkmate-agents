import type { Bundle, Finding, LedgerEvent } from "./types";

export type NodeState =
  | "idle"
  | "not in run"
  | "assigned"
  | "working"
  | "checking"
  | "sent back"
  | "passed"
  | "escalated"
  | "waiting on you"
  | "approved"
  | "void"
  | "stopped"
  | "released";

export type Attempt = {
  attempt: number;
  artifact: string;
  ownerUsage?: Usage;
  verdict?: string;
  stage?: string;
  findings: Finding[];
  checkerUsage?: Usage;
};

export type Usage = {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  latency_ms: number;
};

export type EdgeState =
  "idle" | "active" | "sent back" | "passed" | "escalated";

export type View = {
  nodes: Record<string, NodeState>;
  edges: Record<string, EdgeState>;
  attempts: Record<string, Attempt[]>;
  approval: {
    approver?: string;
    artifacts?: Record<string, string>;
    voidReason?: string;
  } | null;
  totals: Usage & { calls: number };
  last: LedgerEvent | null;
};

export const ownerId = (task: string) => `owner:${task}`;
export const checkerId = (task: string) => `checker:${task}`;
export const SUPERVISOR = "supervisor";
export const PERSON = "person";

function usage(p: Record<string, any>): Usage | undefined {
  if (!("input_tokens" in p)) return undefined;
  return {
    input_tokens: p.input_tokens,
    output_tokens: p.output_tokens,
    cost_usd: p.cost_usd,
    latency_ms: p.latency_ms,
  };
}

/** Fold the first `upTo` ledger events into what the graph should show. */
export function derive(bundle: Bundle, upTo: number): View {
  const roles = bundle.charter.roles;
  const view: View = {
    nodes: { [SUPERVISOR]: "idle", [PERSON]: "idle" },
    edges: {},
    attempts: {},
    approval: null,
    totals: {
      input_tokens: 0,
      output_tokens: 0,
      cost_usd: 0,
      latency_ms: 0,
      calls: 0,
    },
    last: null,
  };
  for (const r of roles) {
    view.nodes[ownerId(r.name)] = "not in run";
    view.nodes[checkerId(r.name)] = "not in run";
    view.attempts[r.name] = [];
  }
  const setEdges = (
    task: string,
    state: Partial<Record<"assign" | "submit" | "back" | "up", EdgeState>>,
  ) => {
    for (const [k, v] of Object.entries(state)) view.edges[`${k}:${task}`] = v;
  };

  for (const e of bundle.events.slice(0, upTo)) {
    view.last = e;
    const p = e.payload;
    const u = usage(p);
    if (u) {
      view.totals.input_tokens += u.input_tokens;
      view.totals.output_tokens += u.output_tokens;
      view.totals.cost_usd += u.cost_usd;
      view.totals.latency_ms += u.latency_ms;
      view.totals.calls += 1;
    }
    const t = e.task ?? "";
    switch (e.kind) {
      case "run_started":
        view.nodes[SUPERVISOR] = "working";
        break;
      case "task_assigned":
        view.nodes[ownerId(t)] = "assigned";
        view.nodes[checkerId(t)] = "idle";
        setEdges(t, { assign: "active" });
        break;
      case "owner_submitted":
        view.nodes[SUPERVISOR] = "passed";
        view.nodes[ownerId(t)] = "working";
        view.nodes[checkerId(t)] = "checking";
        setEdges(t, { assign: "idle", submit: "active", back: "idle" });
        (view.attempts[t] ??= []).push({
          attempt: e.attempt ?? 0,
          artifact: p.artifact,
          ownerUsage: u,
          findings: [],
        });
        break;
      case "checker_verdict": {
        const a = view.attempts[t].at(-1);
        if (a)
          Object.assign(a, {
            verdict: p.verdict,
            stage: p.stage,
            findings: p.findings,
            checkerUsage: u,
          });
        const state: NodeState =
          p.verdict === "pass"
            ? "passed"
            : p.verdict === "send_back"
              ? "sent back"
              : "escalated";
        view.nodes[checkerId(t)] = state;
        setEdges(t, { submit: "idle" });
        break;
      }
      case "task_sent_back":
        view.nodes[ownerId(t)] = "sent back";
        setEdges(t, { back: "sent back" });
        break;
      case "task_passed":
        view.nodes[ownerId(t)] = "passed";
        setEdges(t, { back: "idle", up: "passed" });
        break;
      case "task_escalated":
        view.nodes[ownerId(t)] = "escalated";
        view.nodes[checkerId(t)] = "escalated";
        setEdges(t, { back: "idle", up: "escalated" });
        break;
      case "awaiting_review":
        view.nodes[PERSON] = "waiting on you";
        view.approval = null;
        break;
      case "approved":
        view.nodes[PERSON] = "approved";
        view.approval = { approver: p.approver, artifacts: p.artifacts };
        break;
      case "approval_voided":
        view.nodes[PERSON] = "void";
        view.approval = { ...(view.approval ?? {}), voidReason: p.reason };
        break;
      case "sent_back_by_person":
        view.nodes[PERSON] = "idle";
        view.nodes[ownerId(t)] = "sent back";
        setEdges(t, { up: "sent back" });
        break;
      case "stopped":
        view.nodes[PERSON] = "stopped";
        break;
      case "released":
        view.nodes[PERSON] = "released";
        break;
    }
  }
  return view;
}

export function describe(e: LedgerEvent): string {
  const p = e.payload;
  switch (e.kind) {
    case "run_started":
      return `Run started: ${p.tasks.join(", ")}`;
    case "task_assigned":
      return `Supervisor assigned ${e.task} to ${p.owner}, checked by ${p.checker}`;
    case "owner_submitted":
      return `${p.agent} submitted attempt ${e.attempt}`;
    case "checker_verdict": {
      const first = (p.findings as Finding[]).find((f) => f.blocking);
      const v = p.verdict.replace("_", " ").toUpperCase();
      return first
        ? `${p.agent}: ${v}, ${first.code} ${first.ref ?? ""}`
        : `${p.agent}: ${v}`;
    }
    case "task_sent_back":
      return `Sent back to owner (rework loop ${p.rework_loop})`;
    case "task_passed":
      return `${e.task} passed`;
    case "task_escalated":
      return `${e.task} escalated: ${p.reason}`;
    case "awaiting_review":
      return "Packet ready, waiting for a person";
    case "approved":
      return `Approved by ${p.approver}`;
    case "approval_voided":
      return `Approval VOID: ${p.reason}`;
    case "sent_back_by_person":
      return `${p.by} sent ${e.task} back: "${p.note}"`;
    case "stopped":
      return `Stopped by ${p.by}`;
    case "released":
      return "Released";
    default:
      return e.kind;
  }
}
