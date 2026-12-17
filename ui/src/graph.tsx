import {
  Background,
  BaseEdge,
  EdgeLabelRenderer,
  getBezierPath,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  useNodesState,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { useEffect, useMemo } from "react";
import {
  checkerId,
  ownerId,
  PERSON,
  SUPERVISOR,
  type EdgeState,
  type NodeState,
  type View,
} from "./derive";
import type { Bundle } from "./types";

export const STATE_STYLE: Record<NodeState, { chip: string; ring: string }> = {
  idle: { chip: "bg-zinc-100 text-zinc-600", ring: "border-zinc-300" },
  "not in run": {
    chip: "bg-zinc-100 text-zinc-400",
    ring: "border-dashed border-zinc-300 opacity-60",
  },
  assigned: { chip: "bg-sky-100 text-sky-700", ring: "border-sky-400" },
  working: {
    chip: "bg-sky-100 text-sky-700",
    ring: "border-sky-500 shadow-sky-200 shadow-lg",
  },
  checking: {
    chip: "bg-violet-100 text-violet-700",
    ring: "border-violet-500 shadow-violet-200 shadow-lg animate-pulse",
  },
  "sent back": {
    chip: "bg-red-100 text-red-700",
    ring: "border-red-500 shadow-red-200 shadow-lg",
  },
  passed: {
    chip: "bg-emerald-100 text-emerald-700",
    ring: "border-emerald-500",
  },
  escalated: { chip: "bg-amber-100 text-amber-800", ring: "border-amber-500" },
  "waiting on you": {
    chip: "bg-amber-100 text-amber-800",
    ring: "border-amber-500 shadow-amber-200 shadow-lg animate-pulse",
  },
  approved: {
    chip: "bg-emerald-600 text-white",
    ring: "border-emerald-600 shadow-emerald-200 shadow-lg",
  },
  void: {
    chip: "bg-red-600 text-white",
    ring: "border-red-600 shadow-red-200 shadow-lg",
  },
  stopped: { chip: "bg-zinc-700 text-white", ring: "border-zinc-700" },
  released: { chip: "bg-emerald-700 text-white", ring: "border-emerald-700" },
};

type AgentData = {
  title: string;
  agent: string;
  model?: string;
  family?: string;
  state: NodeState;
  meta?: string;
};

function AgentNode({ data, selected }: NodeProps<Node<AgentData>>) {
  const s = STATE_STYLE[data.state];
  return (
    <div
      className={`w-52 rounded-xl border-2 bg-white px-3 py-2 text-left transition-all duration-500 ${s.ring} ${
        selected ? "ring-2 ring-offset-2 ring-zinc-900" : ""
      }`}
    >
      {HANDLES.map((h) => (
        <Handle
          key={h.id}
          id={h.id}
          type={h.type}
          position={h.pos}
          style={{ left: h.left }}
          className="!opacity-0"
        />
      ))}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wide text-zinc-500">
          {data.title}
        </span>
        {data.family && (
          <span className="rounded bg-zinc-100 px-1.5 text-[10px] font-medium text-zinc-600">
            {data.family}
          </span>
        )}
      </div>
      <div className="truncate text-sm font-semibold text-zinc-900">
        {data.agent}
      </div>
      {data.model && (
        <div className="truncate text-[11px] text-zinc-500">{data.model}</div>
      )}
      <div className="mt-1.5 flex items-center justify-between">
        <span
          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${s.chip}`}
        >
          {data.state}
        </span>
        {data.meta && (
          <span className="text-[11px] tabular-nums text-zinc-500">
            {data.meta}
          </span>
        )}
      </div>
    </div>
  );
}

// t/b: supervisor and person links; tl/bl: owner -> checker; tr/br: checker -> owner.
const HANDLES = [
  { id: "t", type: "target", pos: Position.Top, left: "50%" },
  { id: "b", type: "source", pos: Position.Bottom, left: "50%" },
  { id: "bl", type: "source", pos: Position.Bottom, left: "25%" },
  { id: "tl", type: "target", pos: Position.Top, left: "25%" },
  { id: "tr", type: "source", pos: Position.Top, left: "75%" },
  { id: "br", type: "target", pos: Position.Bottom, left: "75%" },
] as const;

const EDGE_COLOR: Record<EdgeState, string> = {
  idle: "#d4d4d8",
  active: "#0ea5e9",
  "sent back": "#dc2626",
  passed: "#059669",
  escalated: "#d97706",
};

function FlowEdge(
  props: EdgeProps<Edge<{ state: EdgeState; label?: string; side?: "left" | "right" }>>,
) {
  const {
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    data,
    markerEnd,
  } = props;
  const [path, lx, ly] = getBezierPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
  });
  const state = data?.state ?? "idle";
  const color = EDGE_COLOR[state];
  const moving = state === "active" || state === "sent back";
  return (
    <>
      <BaseEdge
        path={path}
        markerEnd={markerEnd}
        style={{
          stroke: color,
          strokeWidth: state === "idle" ? 1.5 : 2.5,
          transition: "stroke 400ms",
        }}
        className={moving ? "cm-dash" : ""}
      />
      {moving && (
        <circle r="5" fill={color}>
          <animateMotion dur="1.2s" repeatCount="indefinite" path={path} />
        </circle>
      )}
      {data?.label && state !== "idle" && (
        <EdgeLabelRenderer>
          <div
            className="nodrag nopan pointer-events-none absolute rounded-md border bg-white px-1.5 py-0.5 text-[10px] font-medium shadow-sm"
            style={{
              transform: `translate(${
                data.side === "left" ? "calc(-100% - 46px)" : data.side === "right" ? "46px" : "-50%"
              }, -50%) translate(${lx}px, ${ly}px)`,
              color,
              borderColor: color,
            }}
          >
            {data.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

const nodeTypes = { agent: AgentNode };
const edgeTypes = { flow: FlowEdge };

export function OrgGraph({
  bundle,
  view,
  selected,
  onSelect,
}: {
  bundle: Bundle;
  view: View;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const roles = bundle.charter.roles;
  const { nodes, edges } = useMemo(() => {
    const colW = 300;
    const width = (roles.length - 1) * colW;
    const nodes: Node<AgentData>[] = [
      {
        id: SUPERVISOR,
        type: "agent",
        position: { x: width / 2 - 104, y: 0 },
        data: {
          title: "Supervisor",
          agent: bundle.charter.supervisor.agent,
          model: bundle.charter.supervisor.model.name,
          family: bundle.charter.supervisor.model.family,
          state: view.nodes[SUPERVISOR],
          meta: "plans only",
        },
      },
      {
        id: PERSON,
        type: "agent",
        position: { x: width / 2 - 104, y: 560 },
        data: {
          title: "Person",
          agent: view.approval?.approver ?? "You review the packet",
          state: view.nodes[PERSON],
          meta: view.totals.calls
            ? `$${view.totals.cost_usd.toFixed(4)}`
            : undefined,
        },
      },
    ];
    const edges: Edge<{ state: EdgeState; label?: string; side?: "left" | "right" }>[] = [];
    roles.forEach((r, i) => {
      const x = i * colW;
      const attempts = view.attempts[r.name] ?? [];
      const last = attempts.at(-1);
      const firstBlocking = last?.findings.find((f) => f.blocking);
      nodes.push(
        {
          id: ownerId(r.name),
          type: "agent",
          position: { x: x - 104, y: 170 },
          data: {
            title: `${r.name} · owner`,
            agent: r.owner.agent,
            model: r.owner.model.name,
            family: r.owner.model.family,
            state: view.nodes[ownerId(r.name)],
            meta: attempts.length ? `attempt ${attempts.length}` : undefined,
          },
        },
        {
          id: checkerId(r.name),
          type: "agent",
          position: { x: x - 104, y: 360 },
          data: {
            title: `${r.name} · checker`,
            agent: r.checker.agent,
            model: r.checker.model.name,
            family: r.checker.model.family,
            state: view.nodes[checkerId(r.name)],
            meta: last?.stage,
          },
        },
      );
      const marker = (s: EdgeState | undefined) => ({
        type: MarkerType.ArrowClosed,
        color: EDGE_COLOR[s ?? "idle"],
      });
      const e = (k: string) => view.edges[`${k}:${r.name}`];
      edges.push(
        {
          id: `assign:${r.name}`,
          source: SUPERVISOR,
          target: ownerId(r.name),
          sourceHandle: "b",
          targetHandle: "t",
          type: "flow",
          data: { state: e("assign") ?? "idle", label: "assign" },
          markerEnd: marker(e("assign")),
        },
        {
          id: `submit:${r.name}`,
          source: ownerId(r.name),
          target: checkerId(r.name),
          sourceHandle: "bl",
          targetHandle: "tl",
          type: "flow",
          data: {
            state: e("submit") ?? "idle",
            label: last ? `attempt ${last.attempt}` : "submit",
            side: "left",
          },
          markerEnd: marker(e("submit")),
        },
        {
          id: `back:${r.name}`,
          source: checkerId(r.name),
          target: ownerId(r.name),
          sourceHandle: "tr",
          targetHandle: "br",
          type: "flow",
          data: {
            state: e("back") ?? "idle",
            label: firstBlocking
              ? `send back: ${firstBlocking.ref ?? firstBlocking.code}`
              : "send back",
            side: "right",
          },
          markerEnd: marker(e("back")),
        },
        {
          id: `up:${r.name}`,
          source: checkerId(r.name),
          target: PERSON,
          sourceHandle: "b",
          targetHandle: "t",
          type: "flow",
          data: {
            state: e("up") ?? "idle",
            label:
              e("up") === "sent back"
                ? "person sent back"
                : e("up") === "escalated"
                  ? "escalated"
                  : "passed",
          },
          markerEnd: marker(e("up")),
        },
      );
    });
    for (const n of nodes) n.selected = n.id === selected;
    return { nodes, edges };
  }, [bundle, roles, view, selected]);

  // Keep React Flow's own copy of each node so measured sizes survive data updates.
  // Passing fresh node objects without this can leave nodes hidden as unmeasured.
  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<Node<AgentData>>([]);
  useEffect(() => {
    setRfNodes((prev) =>
      nodes.map((n) => {
        const p = prev.find((x) => x.id === n.id);
        return p ? { ...p, data: n.data, position: n.position, selected: n.selected } : n;
      }),
    );
  }, [nodes, setRfNodes]);

  return (
    <ReactFlow
      nodes={rfNodes}
      onNodesChange={onNodesChange}
      edges={edges}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      fitView
      fitViewOptions={{ padding: 0.15 }}
      nodesDraggable={false}
      nodesConnectable={false}
      onNodeClick={(_, n) => onSelect(n.id)}
      onPaneClick={() => onSelect(null)}
      proOptions={{ hideAttribution: true }}
      minZoom={0.3}
    >
      <Background gap={24} color="#e4e4e7" />
    </ReactFlow>
  );
}
