export type ModelRef = { family: string; name: string };
export type AgentRef = { agent: string; model: ModelRef };

export type Role = {
  name: string;
  artifact: string;
  depends_on: string[];
  owner: AgentRef;
  checker: AgentRef;
  tools: string[];
  token_budget: number;
  rework_limit: number;
};

export type Finding = {
  code: string;
  detail: string;
  ref: string | null;
  blocking: boolean;
};

export type LedgerEvent = {
  seq: number;
  ts: string;
  run_id: string;
  task: string | null;
  attempt: number | null;
  kind: string;
  payload: Record<string, any>;
  prev_hash: string;
  hash: string;
};

export type Approval = {
  state: "none" | "valid" | "void";
  reason: string | null;
  changed: string[];
  approver: string | null;
  artifacts: Record<string, string> | null;
};

export type Bundle = {
  product: { name: string; tagline: string };
  run_id: string;
  charter: { org: string; supervisor: AgentRef; roles: Role[] };
  state: {
    status: string;
    tasks: Record<
      string,
      { status: string; attempts: number; artifact: string | null }
    >;
    model_calls: number;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
    latency_ms: number;
  };
  approval: Approval | null;
  events: LedgerEvent[];
  artifacts: Record<string, string>;
  packet: Record<string, string>;
  ledger_ok: boolean;
};
