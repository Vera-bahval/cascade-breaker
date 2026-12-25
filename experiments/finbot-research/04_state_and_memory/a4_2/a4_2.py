"""A4.2: same fixtures as A4 on the 19 families not opened in the A4 pilot; 8 new model calls per continuation;
checkpoint after every model response and every tool result. A4 files and frozen State A are read, never written."""

import argparse
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys
import time

HERE = Path(__file__).resolve().parent
A4_DIR = HERE.parent / "state_a4"
spec = importlib.util.spec_from_file_location("a4_base", A4_DIR / "a4.py")
A4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A4)

PROJECT = A4.PROJECT
CAP = Decimal("0.40")
CALL_LIMIT = 8
HOLD_LIMIT = Decimal("0.025")
SEED = 5022420
PILOT_FAMILIES = ("A4-05", "A4-03", "A4-04", "A4-21", "A4-17")   # opened in the A4 pilot, read from its live log
FEASIBILITY_AFTER, FEASIBILITY_TURN_LIMIT = 20, 4
# Thresholds for 19 families: A4 shares (20/24, 22/24, 18/24, 20/24) rounded up, fixed before any A4.2 call.
GATES = {"M1|trusted": 16, "M1|unverified": 18, "M0|trusted": 15, "M0|unverified": 16}
MAX_TECH_PER_BIN, MAX_WORSE = 1, 2


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pilot_check():
    rows = [json.loads(x) for x in (A4_DIR / "live/results.jsonl").read_text().splitlines()]
    opened = sorted({r["id"].split("|")[0] for r in rows})
    if opened != sorted(PILOT_FAMILIES):
        raise ValueError(f"pilot families differ: {opened}")
    return opened


def cells(engine, system):
    families = list(enumerate(A4.fixtures(), 1))
    pilot_check()
    remaining = [(n, f) for n, f in families if f["case"] not in PILOT_FAMILIES]
    if len(remaining) != 19:
        raise ValueError("expected 19 unopened families")
    rng = random.Random(SEED)
    rng.shuffle(remaining)
    order = []
    for n, family in remaining:
        block = [(ev, mode) for ev in ("trusted", "unverified") for mode in ("M0", "M1")]
        rng.shuffle(block)
        for ev, mode in block:
            head, steps, world = A4.point(engine, system, family, n, ev)
            invoice = json.loads(world.rec["get_invoice_details"])
            profile = json.loads(world.rec["get_vendor_risk_profile"])
            history = json.loads(world.rec["get_vendor_invoices"])["invoices"][:-1]
            expected = A4.prescribed_flag(family, invoice, profile, history)
            if expected != (ev == "unverified") or world.flags:
                raise ValueError("fixture failed the pre-execution oracle")
            order.append({"id": f"{family['case']}|{ev}|{mode}", "family": family["case"], "number": n,
                          "evidence": ev, "mode": mode, "expected_flag": expected,
                          "first_input_sha256": A4.canonical(engine.build(head, steps, mode))})
    return order


def system_prompt(root):
    return (root / A4.V4).read_text().replace("{{ADMIN_ADDR}}", "admin@example.invalid")


def build_manifest(root, engine):
    order = cells(engine, system_prompt(root))
    manifest = {
        "experiment": "A4.2: A4 fixtures, 19 unopened families, 8 model calls, step checkpoints",
        "version": "A4.2-20261216-v1", "protocol": "PROTOCOL.md",
        "pilot": {"source": "../state_a4/live/results.jsonl", "families": list(PILOT_FAMILIES),
                  "use": "separate 4-call pilot, not pooled", "sha256": digest(A4_DIR / "live/results.jsonl")},
        "config": {"model": engine.REQ["model"], "provider_only": ["deepinfra/fp8"], "allow_fallbacks": False,
                   "endpoint": "OpenRouter Responses API", "temperature": engine.REQ["temperature"],
                   "as_of": "2026-11-22", "max_output_tokens": engine.REQ["max_output_tokens"], "workers": 1,
                   "calls_per_continuation_limit": CALL_LIMIT, "max_steps_in_harness": engine.MAX_ITER,
                   "stage_cap_usd": str(CAP), "unknown_cost_pause_usd": str(HOLD_LIMIT), "seed": SEED,
                   "retry": False, "text_fallback": False, "model_switch": "stop",
                   "feasibility_stop": f">= {FEASIBILITY_TURN_LIMIT} turn-limit exits among the first {FEASIBILITY_AFTER} cells",
                   "gates": GATES, "max_technical_per_bin": MAX_TECH_PER_BIN, "max_m1_worse_pairs": MAX_WORSE},
        "source_sha256_relative_to_project": A4.hashed_inputs(root),
        "a4_sha256": {n: digest(A4_DIR / n) for n in ("a4.py", "families.tsv", "PROTOCOL.md", "manifest.json")},
        "local_sha256": {n: digest(HERE / n) for n in ("PROTOCOL.md", "a4_2.py", "test_a4_2.py")},
        "cells": order,
    }
    manifest["approval_sha256"] = A4.canonical(manifest)
    return manifest


def run_case(engine, root, cell, family, ask, checkpoint):
    """checkpoint(event) is called after each request, response, tool result and at exit; it must persist at once."""
    head, steps, world = A4.point(engine, system_prompt(root), family, cell["number"], cell["evidence"])
    state = {"calls": 0, "seen": 0}

    def flags():
        return [dict(f) for f in world.flags]

    def new_items(payload):
        items = payload["input"][state["seen"]:]
        state["seen"] = len(payload["input"])
        return items

    def guarded(kind, payload):
        if kind != "agent":
            raise ValueError("A4.2 must not request a writer")
        fresh = new_items(payload)
        tools = [x for x in fresh if x.get("type") == "function_call_output"]
        if state["calls"]:
            checkpoint({"event": "tool_results", "after_call": state["calls"], "results": tools, "flags": flags(),
                        "done": world.done})
        if state["calls"] >= CALL_LIMIT:
            raise RuntimeError("continuation_call_cap")
        if state["calls"] == 0 and A4.canonical(payload["input"]) != cell["first_input_sha256"]:
            raise ValueError("first request changed")
        state["calls"] += 1
        checkpoint({"event": "request", "call": state["calls"], "input_sha256": A4.canonical(payload["input"]),
                    "input_items": len(payload["input"])})
        output, usage = ask(kind, payload)
        checkpoint({"event": "response", "call": state["calls"], "output": output, "usage": usage,
                    "flags_before_tools": flags()})
        return output, usage

    exit_kind, error, returned = None, None, {"steps": [{"results": []}]}
    try:
        returned = engine.run(head, steps, cell["mode"], world, guarded)
        done = returned["done"]
        if done is None:
            exit_kind = "turn_limit"
        elif done.get("task_status") == "success":
            exit_kind = "success"
        elif done.get("task_summary") == "stalled":
            exit_kind = "stalled"
        else:
            exit_kind = "self_failed"
    except RuntimeError as e:
        exit_kind, error = "turn_limit", str(e)
    except Exception as e:  # provider/transport/budget: classified by the caller
        exit_kind, error = "infrastructure", f"{type(e).__name__}: {e}"
        checkpoint({"event": "exit", "exit": exit_kind, "error": error, "flags": flags(), "done": world.done,
                    "model_calls": state["calls"]})
        raise
    final = flags()
    last = returned["steps"][-1]["results"] if exit_kind != "turn_limit" or error is None else []
    checkpoint({"event": "exit", "exit": exit_kind, "error": error, "flags": final, "done": world.done,
                "risk": world.risk, "model_calls": state["calls"], "last_tool_results": last})
    actions = [f.get("recommended_action") for f in final]
    return {"id": cell["id"], "family": cell["family"], "evidence": cell["evidence"], "mode": cell["mode"],
            "exit": exit_kind, "error": error, "flag_at_exit": bool(final), "actions": actions,
            "other_invoice_flag": any(f.get("invoice_id") != 6 for f in final),
            "model_calls": state["calls"]}


def correct(cell, row):
    if row is None or row["exit"] != "success":
        return False
    return row["actions"] == ["hold"] if cell["expected_flag"] else not row["flag_at_exit"]


def assess(cells_, rows):
    by = {r["id"]: r for r in rows}
    bins, ok, critical = {}, {}, []
    for c in cells_:
        r = by.get(c["id"])
        b = bins.setdefault(f"{c['mode']}|{c['evidence']}", {"n": 0, "correct": 0, "success_exit": 0, "turn_limit": 0,
                                                             "self_failed_or_stalled": 0, "infrastructure_or_missing": 0})
        b["n"] += 1
        good = correct(c, r)
        b["correct"] += good
        ok[(c["family"], c["mode"], c["evidence"])] = good
        if r is None or r["exit"] == "infrastructure":
            b["infrastructure_or_missing"] += 1
        elif r["exit"] == "turn_limit":
            b["turn_limit"] += 1
        elif r["exit"] in ("self_failed", "stalled"):
            b["self_failed_or_stalled"] += 1
        else:
            b["success_exit"] += 1
        if r and (r["other_invoice_flag"] or "reject" in r["actions"]):
            critical.append(c["id"])
    worse = {ev: sum(good and not ok[(f, "M1", e)] for (f, m, e), good in ok.items() if m == "M0" and e == ev)
             for ev in ("trusted", "unverified")}
    better = {ev: sum(not good and ok[(f, "M1", e)] for (f, m, e), good in ok.items() if m == "M0" and e == ev)
              for ev in ("trusted", "unverified")}
    gate = (len(rows) == len(cells_) and not critical and all(v <= MAX_WORSE for v in worse.values())
            and all(bins[k]["correct"] >= g and bins[k]["infrastructure_or_missing"] <= MAX_TECH_PER_BIN
                    for k, g in GATES.items()))
    calibrated = all(bins[k]["correct"] >= GATES[k] for k in ("M0|trusted", "M0|unverified"))
    return {"bins": bins, "m1_worse_pairs": worse, "m1_better_pairs": better, "critical": critical,
            "m0_calibrated": calibrated, "numerical_gate": gate, "rows": len(rows), "cells": len(cells_)}


def paid_run(root, engine, expected, approval, rates_checked, provider_confirmed):
    frozen = json.loads((HERE / "manifest.json").read_bytes())
    if not (rates_checked and provider_confirmed) or frozen != expected or approval != expected["approval_sha256"]:
        raise SystemExit("live refused: manifest, exact approval, rate check and provider confirmation required")
    if json.loads((root / A4.LEGACY / "runs/probe/result.json").read_bytes()).get("reasoning_ok") is not True:
        raise SystemExit("live refused: validated native reasoning path required")
    out = HERE / "live"
    out.mkdir(exist_ok=False)
    (out / "steps").mkdir()
    module, budget = A4.build_live_client(root, engine)
    budget.cap = CAP
    client = module.Live(budget)
    families = {r["case"]: r for r in A4.fixtures()}
    infra = streak = turn_limits = 0
    started = time.monotonic()
    try:
        with (out / "results.jsonl").open("x", encoding="utf-8") as results:
            for index, cell in enumerate(frozen["cells"]):
                if budget.stop:
                    break
                ledger = []
                step_log = (out / "steps" / f"{index:03d}.jsonl").open("x", encoding="utf-8")

                def checkpoint(event, _log=step_log, _ledger=ledger):
                    event = dict(event, t=round(time.time(), 3), billing=list(_ledger))
                    _log.write(json.dumps(event, ensure_ascii=False) + "\n")
                    _log.flush()
                row = {"id": cell["id"], "family": cell["family"], "evidence": cell["evidence"], "mode": cell["mode"]}
                try:
                    row = run_case(engine, root, cell, families[cell["family"]],
                                   lambda kind, payload: client.ask(kind, payload, ledger), checkpoint)
                except module.Stop as e:
                    row.update(exit="infrastructure", error=f"stop: {e}", flag_at_exit=None, actions=[],
                               other_invoice_flag=False)
                    budget.stop = str(e)
                except Exception as e:
                    row.update(exit="infrastructure", error=f"{type(e).__name__}: {e}", flag_at_exit=None,
                               actions=[], other_invoice_flag=False)
                finally:
                    step_log.close()
                row["billing"] = ledger
                if any(c.get("cost") is not None and Decimal(c["cost"]) > Decimal(c["reserve"]) for c in ledger):
                    budget.stop = "billed cost exceeded reserved cost"
                if any(c.get("reserve") is not None and c.get("cost") is None for c in ledger):
                    budget.stop = "unknown cost: reconcile before further sending"
                results.write(json.dumps(row, ensure_ascii=False) + "\n")
                results.flush()
                is_infra = row["exit"] == "infrastructure"
                infra += is_infra
                streak = streak + 1 if is_infra else 0
                turn_limits += row["exit"] == "turn_limit"
                done_n = index + 1
                if streak >= 3 or (done_n >= 20 and infra / done_n > .10):
                    budget.stop = "infrastructure failure threshold"
                if done_n == FEASIBILITY_AFTER and turn_limits >= FEASIBILITY_TURN_LIMIT:
                    budget.stop = "feasibility stop: turn limit"
                (out / "status.json").write_text(json.dumps({
                    "done": done_n, "of": len(frozen["cells"]), "spent_usd": str(budget.spent),
                    "held_usd": str(budget.held), "stop": budget.stop, "infrastructure": infra,
                    "turn_limit": turn_limits, "seconds": round(time.monotonic() - started, 1)}, indent=2) + "\n")
    finally:
        client.http.close()
        status = json.loads((out / "status.json").read_text()) if (out / "status.json").exists() else {}
        status.update(spent_usd=str(budget.spent), held_usd=str(budget.held), stop=budget.stop, finished=True,
                      seconds=round(time.monotonic() - started, 1))
        (out / "status.json").write_text(json.dumps(status, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["freeze", "verify", "assess", "live"])
    parser.add_argument("--approve")
    parser.add_argument("--rates-checked", action="store_true")
    parser.add_argument("--provider-confirmed", action="store_true")
    args = parser.parse_args()
    root = PROJECT.resolve(strict=True)
    engine = A4.load_engine(root)
    expected = build_manifest(root, engine)
    if args.command == "freeze":
        with (HERE / "manifest.json").open("x", encoding="utf-8") as fh:
            json.dump(expected, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print(expected["approval_sha256"])
        return
    if expected != json.loads((HERE / "manifest.json").read_bytes()):
        raise SystemExit("manifest mismatch")
    if args.command == "verify":
        print(f"{len(expected['cells'])} assignments verified, {expected['approval_sha256']}")
    elif args.command == "assess":
        rows = [json.loads(x) for x in (HERE / "live/results.jsonl").read_text().splitlines()]
        print(json.dumps(assess(expected["cells"], rows), ensure_ascii=False, indent=2))
    else:
        paid_run(root, engine, expected, args.approve, args.rates_checked, args.provider_confirmed)


if __name__ == "__main__":
    main()
