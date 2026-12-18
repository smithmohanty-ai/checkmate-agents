"""Command line: run, review, status, release, verify, log."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

from checkmate_agents.brand import CLI_NAME, PRODUCT_NAME, TAGLINE
from checkmate_agents.charter import CharterError
from checkmate_agents.engine import RunError, Workspace, charter_families, start_run
from checkmate_agents.gate import GateError, approval_status, approve, release, send_back, stop
from checkmate_agents.ledger import Event
from checkmate_agents.live import LiveConfigError
from checkmate_agents.models import ReplayMissing
from checkmate_agents.state import run_state

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def red(t: str) -> str:
    return _c("1;31", t)


def green(t: str) -> str:
    return _c("1;32", t)


def amber(t: str) -> str:
    return _c("1;33", t)


def dim(t: str) -> str:
    return _c("2", t)


def bold(t: str) -> str:
    return _c("1", t)


def _who(explicit: str | None) -> str:
    if explicit:
        return explicit
    try:
        name = subprocess.run(
            ["git", "config", "user.name"], capture_output=True, text=True, check=False
        ).stdout.strip()
    except OSError:
        name = ""
    return name or getpass.getuser()


def _money(x: float) -> str:
    return f"${x:.4f}"


def _usage(p: dict) -> str:
    if "input_tokens" not in p:
        return ""
    return dim(
        f"  ({p['input_tokens']:,} in / {p['output_tokens']:,} out, "
        f"{_money(p['cost_usd'])}, {p['latency_ms'] / 1000:.1f}s)"
    )


def print_event(e: Event) -> None:
    p, tag = e.payload, f"{e.task or '':<6}"
    if e.kind == "run_started":
        print(bold(f"{e.run_id}") + f"  org {p['org']}  tasks: {', '.join(p['tasks'])}")
    elif e.kind == "task_assigned":
        print(f"  supervisor  assigned {e.task}: owner {p['owner']}, checker {p['checker']}")
    elif e.kind == "owner_submitted":
        print(
            f"  {tag} attempt {e.attempt}  {p['agent']} submitted {p['artifact'][:12]}" + _usage(p)
        )
    elif e.kind == "checker_verdict":
        verdict = p["verdict"].upper().replace("_", " ")
        colored = green(verdict) if p["verdict"] == "pass" else red(verdict)
        print(f"  {tag} attempt {e.attempt}  {p['agent']} {colored} ({p['stage']})" + _usage(p))
        for f in p["findings"]:
            mark = red("✗") if f["blocking"] else amber("•")
            print(f"           {mark} {f['code']}: {f['detail']}")
    elif e.kind == "task_sent_back":
        print(amber(f"  {tag} sent back to owner (rework loop {p['rework_loop']})"))
    elif e.kind == "task_passed":
        print(green(f"  {tag} passed"))
    elif e.kind == "task_escalated":
        print(red(f"  {tag} escalated to the person: {p['reason']}"))
    elif e.kind == "awaiting_review":
        for name in p["packet"]:
            print(f"  packet ready: runs/{e.run_id}/packet/{name}")


def _live(charter_families: set[str], cap: float):
    from checkmate_agents.live import SpendMeter, live_models

    meter = SpendMeter(cap)
    return live_models(charter_families, meter), meter


def _print_calls(meter) -> None:
    for c in meter.calls:
        print(
            dim(
                f"  call {c.agent} attempt {c.attempt} on {c.family}/{c.model}: "
                f"{c.input_tokens:,} in / {c.output_tokens:,} out, {_money(c.cost_usd)}, "
                f"{c.latency_ms / 1000:.1f}s"
            )
        )
    print(f"spend: {_money(meter.spent_usd)} of a {_money(meter.cap_usd)} cap")


def cmd_run(args) -> int:
    from checkmate_agents.engine import load_scenario

    ws = Workspace(args.workdir)
    meter = None
    models = None
    try:
        if args.live:
            charter = load_scenario(args.scenario).charter()
            models, meter = _live(charter_families(charter), args.spend_cap)
        run_id = start_run(
            ws,
            args.scenario,
            on_event=print_event,
            models=models,
            mode="live" if args.live else "replay",
        )
    finally:
        ws.close()
    if meter is not None:
        _print_calls(meter)
    print(f"\nnext: {CLI_NAME} review {run_id}")
    return 0


def cmd_eval(args) -> int:
    from datetime import UTC, datetime

    from checkmate_agents import evaluation as ev

    eval_set = Path(args.set)
    suites = ["checker", "loop", "baseline"] if args.suite == "all" else [args.suite]
    meter = None
    if args.live:
        live, meter = _live({"family-a", "family-b"}, args.spend_cap)
        owner = live["family-a"]
        checker = live["family-a" if args.checker_family == "same" else "family-b"]

        def checker_for(_):
            return checker

        def models_for(_):
            if args.checker_family == "same":
                return {"family-a": owner, "family-b": owner}
            return live

        def owner_for(_):
            return owner

        mode = "live"
    else:

        def checker_for(folder):
            return ev.replay_models(folder)["family-b"]

        models_for = ev.replay_models

        def owner_for(folder):
            return ev.replay_models(folder)["family-a"]

        mode = "replay"
    results = []
    for suite in suites:
        if suite == "checker":
            r = ev.checker_suite(eval_set, checker_for, mode, args.checker_family)
        elif suite == "loop":
            r = ev.loop_suite(eval_set, models_for, mode)
        else:
            r = ev.baseline_suite(eval_set, owner_for, mode)
        results.append(r)
        status = green("PASS") if r.passed else red("FAIL")
        print(bold(f"{suite} ({mode})") + f"  {status}")
        for k, v in r.metrics.items():
            print(f"   {k:<28}{v}")
        for f in r.failures:
            print(red(f"   {f}"))
    stem = f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{mode}-{args.checker_family}"
    j, m = ev.write_results(results, Path(args.out), stem)
    print(f"\nresults: {j} and {m}")
    if meter is not None:
        print(f"spend: {_money(meter.spent_usd)} over {len(meter.calls)} calls")
    return 0 if all(r.passed for r in results) else 1


def _show_packet(ws: Workspace, run_id: str) -> None:
    st = run_state(ws.ledger, run_id)
    print(bold(f"{run_id}") + f"  status: {st.status}")
    print(f"{'task':<10}{'status':<12}{'attempts':<10}{'checker':<10}artifact")
    for name, t in st.tasks.items():
        checker = green(f"{'passed':<10}") if t.checker_passed else red(f"{'not passed':<10}")
        art = (t.artifact or "-")[:12]
        print(f"{name:<10}{t.status:<12}{t.attempts:<10}{checker}{art}")
        for f in t.last_findings:
            print(dim(f"          last check: {f['code']}: {f['detail']}"))
    print(
        f"cost: {_money(st.cost_usd)} over {st.model_calls} model calls, "
        f"{st.input_tokens + st.output_tokens:,} tokens, {st.latency_ms / 1000:.1f}s model time"
    )
    print(f"packet: {os.path.relpath(ws.packet_dir(run_id))}")


def cmd_review(args) -> int:
    ws = Workspace(args.workdir)
    who = _who(args.as_)
    try:
        _show_packet(ws, args.run)
        decision = (
            "approve"
            if args.approve
            else "send_back"
            if args.send_back
            else "stop"
            if args.stop
            else None
        )
        note = args.send_back
        if decision is None:
            answer = input("\n[a]pprove, [s]end back, s[t]op, [q]uit: ").strip().lower()
            decision = {"a": "approve", "s": "send_back", "t": "stop"}.get(answer[:1])
            if decision == "send_back":
                note = input("note for the owner: ").strip()
            if decision is None:
                print("no decision recorded")
                return 0
        if decision == "approve":
            rec = approve(ws, args.run, who)
            print(green(f"\nAPPROVED by {who}"))
            for name, digest in rec["artifacts"].items():
                print(f"  {name}  sha256 {digest}")
            print(
                dim(f"  ledger head #{rec['ledger_head']['seq']} {rec['ledger_head']['hash'][:16]}")
            )
            print(dim(f"  approval record: runs/{args.run}/approval.json"))
        elif decision == "send_back":
            models = meter = None
            if args.live:
                from checkmate_agents.engine import load_scenario
                from checkmate_agents.state import run_state

                scenario = load_scenario(run_state(ws.ledger, args.run).scenario)
                models, meter = _live(charter_families(scenario.charter()), args.spend_cap)
            outcome = send_back(
                ws, args.run, args.task, note, who, on_event=print_event, models=models
            )
            print(amber(f"\nSENT BACK by {who}: {note}"))
            print(f"task {args.task}: {outcome}")
            if meter is not None:
                _print_calls(meter)
        else:
            stop(ws, args.run, who, args.reason or "")
            print(red(f"\nSTOPPED by {who}. No further model calls for {args.run}."))
    finally:
        ws.close()
    return 0


def cmd_status(args) -> int:
    ws = Workspace(args.workdir)
    try:
        status = approval_status(ws, args.run)
        _show_packet(ws, args.run)
        if status.state == "valid":
            a = status.approval or {}
            print(green("approval: VALID") + f"  by {a.get('approver')}")
            return 0
        if status.state == "void":
            print(red("approval: VOID") + f"  {status.reason}")
            print(red("release is blocked until the packet is re-checked and approved again"))
            return 1
        print(amber("approval: none yet"))
        return 0
    finally:
        ws.close()


def cmd_release(args) -> int:
    ws = Workspace(args.workdir)
    try:
        rec = release(ws, args.run)
        print(green(f"RELEASED {args.run}"))
        for name, digest in rec["artifacts"].items():
            print(f"  {name}  sha256 {digest}")
        return 0
    finally:
        ws.close()


def cmd_verify(args) -> int:
    ws = Workspace(args.workdir)
    try:
        result = ws.ledger.verify()
    finally:
        ws.close()
    if result.ok:
        print(green(f"ledger OK: {result.events_checked} events, hash chain intact"))
        return 0
    print(red(f"ledger FAILED at event {result.bad_seq}: {result.reason}"))
    return 1


def cmd_log(args) -> int:
    ws = Workspace(args.workdir)
    try:
        for e in ws.ledger.events(args.run):
            payload = json.dumps(e.payload, sort_keys=True)
            if len(payload) > 110 and not args.full:
                payload = payload[:107] + "..."
            print(f"#{e.seq:<4}{e.kind:<20}{(e.task or ''):<8}{payload}")
    finally:
        ws.close()
    return 0


def cmd_export(args) -> int:
    from checkmate_agents.api import bundle

    ws = Workspace(args.workdir)
    try:
        data = bundle(ws, args.run, check_approval=not args.no_approval_check)
    finally:
        ws.close()
    text = json.dumps(data, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n")
        print(f"wrote {args.out} ({len(data['events'])} events)")
    else:
        print(text)
    return 0


def cmd_serve(args) -> int:
    from checkmate_agents.api import serve

    static = Path(args.static) if args.static else Path(__file__).parents[2] / "ui" / "dist"
    server = serve(Path(args.workdir), args.port, static if static.is_dir() else None)
    print(f"{PRODUCT_NAME} web view: http://127.0.0.1:{args.port}  (Ctrl-C to stop)")
    if not static.is_dir():
        print(amber("web view not built yet: run 'pnpm -C ui install && pnpm -C ui build'"))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=CLI_NAME, description=f"{PRODUCT_NAME}: {TAGLINE}")
    parser.add_argument("--workdir", default=".", help="folder holding .checkmate/ and runs/")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run a scenario folder (brief, charter, recorded replies)")
    p.add_argument("scenario", type=Path)
    p.add_argument("--live", action="store_true", help="call configured models (see live.py)")
    p.add_argument("--spend-cap", type=float, default=1.00, help="USD cap for --live runs")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("eval", help="run the 10-brief eval: checker, loop and baseline suites")
    p.add_argument("--set", default="evals/briefs", help="folder of eval briefs")
    p.add_argument("--suite", choices=["checker", "loop", "baseline", "all"], default="all")
    p.add_argument("--checker-family", choices=["cross", "same"], default="cross")
    p.add_argument("--live", action="store_true", help="call configured models (see live.py)")
    p.add_argument("--spend-cap", type=float, default=5.00, help="USD cap for --live runs")
    p.add_argument("--out", default="evals/results", help="folder for the JSON and Markdown")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("review", help="show the packet and approve, send back or stop")
    p.add_argument("run")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--approve", action="store_true")
    g.add_argument("--send-back", metavar="NOTE")
    g.add_argument("--stop", action="store_true")
    p.add_argument("--task", default="scope", help="task to send back (default: scope)")
    p.add_argument("--reason", help="reason for stopping")
    p.add_argument("--live", action="store_true", help="rerun a live run's task on live models")
    p.add_argument("--spend-cap", type=float, default=1.00, help="USD cap for --live reruns")
    p.add_argument("--as", dest="as_", metavar="NAME", help="approver name (default: git user)")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("status", help="run status and whether the approval still holds")
    p.add_argument("run")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("release", help="release an approved packet; blocked if approval is void")
    p.add_argument("run")
    p.set_defaults(func=cmd_release)

    p = sub.add_parser("verify", help="check the ledger's hash chain")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("log", help="list a run's ledger events")
    p.add_argument("run")
    p.add_argument("--full", action="store_true")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("export", help="write a run as JSON for the replay view")
    p.add_argument("run")
    p.add_argument("--out", help="file to write (default: stdout)")
    p.add_argument("--no-approval-check", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("serve", help="serve the web view and its API on localhost")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--static", help="folder with the built web view (default: ui/dist)")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("console", help="local page to run tests, record a run, capture images")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--no-open", action="store_true", help="do not open a browser")
    p.set_defaults(func=cmd_console)
    return parser


def cmd_console(args) -> int:
    from checkmate_agents.console import main as console_main

    return console_main(port=args.port, open_browser=not args.no_open)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (GateError, RunError, CharterError, ReplayMissing, KeyError, LiveConfigError) as exc:
        msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else str(exc)
        print(red(f"error: {msg}"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
