import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import {
  checkerId,
  describe,
  ownerId,
  PERSON,
  SUPERVISOR,
  type Attempt,
  type View,
} from "./derive";
import { STATE_STYLE } from "./graph";
import type { Bundle, LedgerEvent } from "./types";

const money = (n: number) => `$${n.toFixed(4)}`;
const num = (n: number) => n.toLocaleString("en-US");

function Pretty({ text }: { text?: string }) {
  if (!text) return <p className="text-sm text-zinc-500">Not stored.</p>;
  let shown = text;
  try {
    shown = JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    /* plain text */
  }
  return (
    <pre className="max-h-[48vh] overflow-auto rounded-lg bg-zinc-950 p-3 text-[11px] leading-relaxed text-zinc-100">
      {shown}
    </pre>
  );
}

function AttemptCard({
  a,
  bundle,
  side,
}: {
  a: Attempt;
  bundle: Bundle;
  side: "owner" | "checker";
}) {
  const u = side === "owner" ? a.ownerUsage : a.checkerUsage;
  const verdictColor =
    a.verdict === "pass"
      ? "text-emerald-700"
      : a.verdict === "send_back"
        ? "text-red-700"
        : "text-amber-700";
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <div className="flex items-center justify-between text-sm">
        <span className="font-semibold">Attempt {a.attempt}</span>
        {a.verdict && (
          <span className={`font-semibold uppercase ${verdictColor}`}>
            {a.verdict.replace("_", " ")}{" "}
            <span className="font-normal text-zinc-500">({a.stage})</span>
          </span>
        )}
      </div>
      {u ? (
        <div className="grid grid-cols-4 gap-2 text-center text-[11px]">
          <Stat label="in tokens" value={num(u.input_tokens)} />
          <Stat label="out tokens" value={num(u.output_tokens)} />
          <Stat label="cost" value={money(u.cost_usd)} />
          <Stat label="latency" value={`${u.latency_ms} ms`} />
        </div>
      ) : (
        side === "checker" && (
          <p className="text-[11px] text-zinc-500">
            Rule checks only: no model call.
          </p>
        )
      )}
      {a.findings.length > 0 && (
        <ul className="space-y-1">
          {a.findings.map((f, i) => (
            <li
              key={i}
              className={`rounded-md px-2 py-1 text-[12px] ${f.blocking ? "bg-red-50 text-red-800" : "bg-zinc-50 text-zinc-700"}`}
            >
              <span className="font-mono font-semibold">{f.code}</span>{" "}
              {f.ref && <span className="font-mono">{f.ref}</span>}
              <div>{f.detail}</div>
            </li>
          ))}
        </ul>
      )}
      {side === "owner" && <Pretty text={bundle.artifacts[a.artifact]} />}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-zinc-50 py-1">
      <div className="font-semibold tabular-nums text-zinc-900">{value}</div>
      <div className="text-zinc-500">{label}</div>
    </div>
  );
}

export function DetailsSheet({
  id,
  bundle,
  view,
  onClose,
}: {
  id: string | null;
  bundle: Bundle;
  view: View;
  onClose: () => void;
}) {
  const role = bundle.charter.roles.find(
    (r) => id === ownerId(r.name) || id === checkerId(r.name),
  );
  const side = id?.startsWith("owner:") ? "owner" : "checker";
  const agent = role ? (side === "owner" ? role.owner : role.checker) : null;
  const briefHash = bundle.events[0]?.payload.brief as string | undefined;
  return (
    <Sheet open={id !== null} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="overflow-y-auto data-[side=right]:w-[560px] data-[side=right]:sm:max-w-[560px]">
        <SheetHeader>
          <SheetTitle>
            {id === SUPERVISOR
              ? `Supervisor · ${bundle.charter.supervisor.agent}`
              : id === PERSON
                ? "Person · review gate"
                : `${role?.name} · ${side} · ${agent?.agent}`}
          </SheetTitle>
          <SheetDescription>
            {agent &&
              `${agent.model.name} (${agent.model.family}) · token budget ${num(role!.token_budget)} · rework limit ${role!.rework_limit}`}
            {id === SUPERVISOR &&
              "Plans the order of work from the charter. Never writes or approves an artifact."}
            {id === PERSON &&
              "Approval binds the packet's file hashes and the ledger head. Any later edit voids it."}
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-3 px-4 pb-6">
          {id && STATE_STYLE[view.nodes[id]] && (
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATE_STYLE[view.nodes[id]].chip}`}
            >
              {view.nodes[id]}
            </span>
          )}
          {role && view.attempts[role.name].length === 0 && (
            <p className="text-sm text-zinc-500">
              This role is in the charter but not in this run.
            </p>
          )}
          {role &&
            view.attempts[role.name].map((a) => (
              <AttemptCard key={a.attempt} a={a} bundle={bundle} side={side} />
            ))}
          {id === SUPERVISOR && (
            <>
              <h4 className="text-sm font-semibold">Brief</h4>
              <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-lg bg-zinc-50 p-3 text-[12px]">
                {briefHash ? bundle.artifacts[briefHash] : "Not stored."}
              </pre>
            </>
          )}
          {id === PERSON &&
            Object.entries(bundle.packet).map(([name, text]) => (
              <div key={name}>
                <h4 className="mb-1 font-mono text-sm font-semibold">
                  packet/{name}
                </h4>
                <Pretty text={text} />
              </div>
            ))}
        </div>
      </SheetContent>
    </Sheet>
  );
}

export function ReviewPanel({
  bundle,
  view,
  live,
  atEnd,
  onDecide,
  busy,
  error,
}: {
  bundle: Bundle;
  view: View;
  live: boolean;
  atEnd: boolean;
  onDecide: (body: Record<string, string>) => void;
  busy: boolean;
  error: string | null;
}) {
  const [note, setNote] = useState("");
  const [who, setWho] = useState("");
  const ap = bundle.approval;
  const person = view.nodes[PERSON];
  const finalState = atEnd ? (ap?.state ?? "none") : null;
  const canAct = live && atEnd && !busy;
  return (
    <div className="space-y-3">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
        Review gate
      </h3>
      {finalState === "void" || person === "void" ? (
        <div className="rounded-lg border-2 border-red-600 bg-red-50 p-3 text-sm text-red-800">
          <div className="text-base font-bold">APPROVAL VOID</div>
          <div>{ap?.reason ?? view.approval?.voidReason}</div>
          {ap?.changed?.length ? (
            <div className="mt-1 font-mono text-xs">
              changed: {ap.changed.join(", ")}
            </div>
          ) : null}
          <div className="mt-1 text-xs">
            Release is blocked. A void is final; restoring the old bytes does
            not bring it back.
          </div>
        </div>
      ) : person === "approved" ? (
        <div className="rounded-lg border-2 border-emerald-600 bg-emerald-50 p-3 text-sm text-emerald-900">
          <div className="text-base font-bold">APPROVED</div>
          <div>by {view.approval?.approver}</div>
          {view.approval?.artifacts &&
            Object.entries(view.approval.artifacts).map(([n, h]) => (
              <div key={n} className="font-mono text-xs">
                {n} sha256 {h.slice(0, 12)}…
              </div>
            ))}
        </div>
      ) : person === "waiting on you" ? (
        <div className="rounded-lg border-2 border-amber-500 bg-amber-50 p-3 text-sm text-amber-900">
          <div className="text-base font-bold">Waiting on you</div>
          <div>
            The packet passed its checker. Nothing ships until a person approves
            it.
          </div>
        </div>
      ) : (
        <div className="rounded-lg border bg-zinc-50 p-3 text-sm text-zinc-600">
          Work in progress.
        </div>
      )}

      {live ? (
        <div className="space-y-2">
          <input
            className="w-full rounded-md border px-2 py-1 text-sm"
            value={who}
            onChange={(e) => setWho(e.target.value)}
            aria-label="Reviewer name"
            placeholder="Your name"
          />
          <div className="grid grid-cols-2 gap-2">
            <Button
              disabled={!canAct || person !== "waiting on you"}
              onClick={() => onDecide({ decision: "approve", by: who.trim() || "reviewer" })}
            >
              Approve
            </Button>
            <Button
              disabled={!canAct || person !== "approved"}
              variant="outline"
              onClick={() => onDecide({ decision: "release" })}
            >
              Release
            </Button>
          </div>
          <Textarea
            placeholder="Note for the owner, e.g. AC-05 should say 45 days"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="text-sm"
          />
          <div className="grid grid-cols-2 gap-2">
            <Button
              disabled={!canAct || !note.trim()}
              variant="secondary"
              onClick={() =>
                onDecide({
                  decision: "send_back",
                  note,
                  by: who,
                  task: "scope",
                })
              }
            >
              Send back
            </Button>
            <Button
              disabled={!canAct || ["stopped", "released"].includes(person)}
              variant="destructive"
              onClick={() => onDecide({ decision: "stop", by: who })}
            >
              Stop
            </Button>
          </div>
          {!atEnd && (
            <p className="text-xs text-zinc-500">
              Jump to the latest event to act.
            </p>
          )}
          {error && (
            <p className="rounded-md bg-red-50 px-2 py-1 text-xs text-red-700">
              {error}
            </p>
          )}
        </div>
      ) : (
        <p className="text-xs text-zinc-500">
          Replay of a recorded run. Start `checkmate serve` to approve or send
          back.
        </p>
      )}
    </div>
  );
}

export function EventList({
  events,
  upTo,
  onPick,
}: {
  events: LedgerEvent[];
  upTo: number;
  onPick: (n: number) => void;
}) {
  return (
    <ol className="space-y-1">
      {events.map((e, i) => {
        const shown = i < upTo;
        const current = i === upTo - 1;
        const bad =
          /send_back|voided|escalated|stopped/.test(e.kind) ||
          e.payload.verdict === "send_back";
        const good =
          /passed|approved|released/.test(e.kind) ||
          e.payload.verdict === "pass";
        return (
          <li key={e.seq}>
            <button
              onClick={() => onPick(i + 1)}
              className={`flex w-full gap-2 rounded-md px-2 py-1 text-left text-[12px] transition ${
                current
                  ? "bg-zinc-900 text-white"
                  : shown
                    ? "hover:bg-zinc-100"
                    : "text-zinc-400 hover:bg-zinc-50"
              }`}
            >
              <span className="w-6 shrink-0 tabular-nums opacity-60">
                #{e.seq}
              </span>
              <span
                className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                  !shown
                    ? "bg-zinc-200"
                    : bad
                      ? "bg-red-500"
                      : good
                        ? "bg-emerald-500"
                        : "bg-sky-500"
                }`}
              />
              <span className="min-w-0 flex-1">{describe(e)}</span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
