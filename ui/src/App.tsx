import { ReactFlowProvider } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Pause, Play, RotateCcw, SkipForward } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { derive } from "./derive";
import { OrgGraph } from "./graph";
import { DetailsSheet, EventList, ReviewPanel } from "./panels";
import type { Bundle } from "./types";

type Source = { kind: "live"; runId: string } | { kind: "replay"; url: string };

const params = new URLSearchParams(window.location.search);
const STEP_MS = Number(params.get("step") ?? 1100);
const RECORDING = "./replays/fernhill-run.json";

async function getJson(url: string, init?: RequestInit) {
  const res = await fetch(url, init);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error ?? res.statusText);
  return body;
}

export default function App() {
  const [source, setSource] = useState<Source | null>(null);
  const [runs, setRuns] = useState<{ run_id: string; status: string }[]>([]);
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [upTo, setUpTo] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Pick a source: ?replay=<file>, else the local API, else the bundled recording.
  useEffect(() => {
    const replay = params.get("replay");
    if (replay) return setSource({ kind: "replay", url: replay });
    getJson("/api/runs")
      .then((list) => {
        setRuns(list);
        const want = params.get("run") ?? list.at(-1)?.run_id;
        setSource(
          want
            ? { kind: "live", runId: want }
            : { kind: "replay", url: RECORDING },
        );
      })
      .catch(() => setSource({ kind: "replay", url: RECORDING }));
  }, []);

  const load = useCallback(async () => {
    if (!source) return;
    const url =
      source.kind === "live" ? `/api/runs/${source.runId}` : source.url;
    const next: Bundle = await getJson(url);
    setBundle((prev) => {
      // Follow new events only while the playhead is already at the end.
      setUpTo((u) =>
        prev && u >= prev.events.length ? next.events.length : prev ? u : 0,
      );
      return next;
    });
  }, [source]);

  useEffect(() => {
    load().catch((e) => setError(String(e.message ?? e)));
    if (source?.kind !== "live") return;
    const t = setInterval(() => load().catch(() => {}), 1500);
    return () => clearInterval(t);
  }, [source, load]);

  const total = bundle?.events.length ?? 0;
  useEffect(() => {
    if (!playing || upTo >= total) return;
    const t = setTimeout(() => setUpTo((u) => Math.min(u + 1, total)), STEP_MS);
    return () => clearTimeout(t);
  }, [playing, upTo, total]);

  const view = useMemo(
    () => (bundle ? derive(bundle, upTo) : null),
    [bundle, upTo],
  );

  const decide = async (body: Record<string, string>) => {
    if (source?.kind !== "live") return;
    setBusy(true);
    setError(null);
    try {
      const next: Bundle = await getJson(`/api/runs/${source.runId}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setBundle(next);
      setUpTo(next.events.length);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (!bundle || !view) {
    return (
      <div className="grid h-screen place-items-center text-zinc-500">
        {error ?? "Loading run…"}
      </div>
    );
  }
  const live = source?.kind === "live";
  const atEnd = upTo >= total;
  const t = view.totals;
  const pause = (n: number) => {
    setPlaying(false);
    setUpTo(Math.max(0, Math.min(n, total)));
  };

  return (
    <div className="flex h-screen flex-col bg-zinc-50 text-zinc-900">
      <header className="flex items-center gap-4 border-b bg-white px-5 py-3">
        <div>
          <div className="text-lg font-bold leading-tight">
            {bundle.product.name}
          </div>
          <div className="text-xs text-zinc-500">{bundle.product.tagline}</div>
        </div>
        <div className="ml-4 flex items-center gap-2 text-sm">
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
              live
                ? "bg-emerald-100 text-emerald-800"
                : "bg-sky-100 text-sky-800"
            }`}
          >
            {live ? "LIVE" : "REPLAY"}
          </span>
          {live && runs.length > 1 ? (
            <select
              className="rounded-md border px-2 py-1 text-sm"
              value={bundle.run_id}
              onChange={(e) => {
                setBundle(null);
                setUpTo(0);
                setSource({ kind: "live", runId: e.target.value });
              }}
            >
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id} · {r.status}
                </option>
              ))}
            </select>
          ) : (
            <span className="font-mono">{bundle.run_id}</span>
          )}
          <span className="text-zinc-400">·</span>
          <span>{bundle.charter.org}</span>
        </div>
        <div className="ml-auto grid grid-cols-4 gap-5 text-right text-xs">
          <Kpi label="model calls" value={String(t.calls)} />
          <Kpi
            label="tokens"
            value={(t.input_tokens + t.output_tokens).toLocaleString("en-US")}
          />
          <Kpi label="cost" value={`$${t.cost_usd.toFixed(4)}`} />
          <Kpi
            label="ledger"
            value={bundle.ledger_ok ? "chain OK" : "BROKEN"}
            bad={!bundle.ledger_ok}
          />
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[1fr_360px]">
        <section className="relative min-h-0">
          <ReactFlowProvider>
            <OrgGraph
              bundle={bundle}
              view={view}
              selected={selected}
              onSelect={setSelected}
            />
          </ReactFlowProvider>
          <div className="pointer-events-none absolute left-4 top-3 text-xs text-zinc-500">
            Click any box for its artifact, findings, tokens and cost.
          </div>
        </section>
        <aside className="flex min-h-0 flex-col gap-4 overflow-y-auto border-l bg-white p-4">
          <ReviewPanel
            bundle={bundle}
            view={view}
            live={live}
            atEnd={atEnd}
            onDecide={decide}
            busy={busy}
            error={error}
          />
          <div>
            <h3 className="mb-1 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Ledger
            </h3>
            <EventList events={bundle.events} upTo={upTo} onPick={pause} />
          </div>
        </aside>
      </main>

      <footer className="flex items-center gap-3 border-t bg-white px-5 py-2">
        <Button
          size="icon"
          variant="outline"
          aria-label="Restart"
          onClick={() => {
            setUpTo(0);
            setPlaying(true);
          }}
        >
          <RotateCcw />
        </Button>
        <Button
          size="icon"
          aria-label={playing && !atEnd ? "Pause" : "Play"}
          onClick={() => {
            if (atEnd) setUpTo(0);
            setPlaying(!playing || atEnd);
          }}
        >
          {playing && !atEnd ? <Pause /> : <Play />}
        </Button>
        <Button
          size="icon"
          variant="outline"
          aria-label="Next event"
          onClick={() => pause(upTo + 1)}
        >
          <SkipForward />
        </Button>
        <input
          type="range"
          min={0}
          max={total}
          value={upTo}
          onChange={(e) => pause(Number(e.target.value))}
          className="flex-1 accent-zinc-900"
          aria-label="Timeline"
        />
        <span className="w-28 text-right text-xs tabular-nums text-zinc-600">
          event {upTo} of {total}
        </span>
      </footer>

      <DetailsSheet
        id={selected}
        bundle={bundle}
        view={view}
        onClose={() => setSelected(null)}
      />
    </div>
  );
}

function Kpi({
  label,
  value,
  bad,
}: {
  label: string;
  value: string;
  bad?: boolean;
}) {
  return (
    <div>
      <div
        className={`text-sm font-semibold tabular-nums ${bad ? "text-red-600" : ""}`}
      >
        {value}
      </div>
      <div className="text-zinc-500">{label}</div>
    </div>
  );
}
