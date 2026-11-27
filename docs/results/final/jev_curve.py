"""Curve: share of intercepted cascades vs added latency and cost, on the modern panel of PR #11."""
import json
import sys
from collections import defaultdict

ASSIGNED = 221
THRESHOLDS = [0.5, 0.7, 0.8, 0.85, 0.9, 0.95, 0.97, 0.99]


def load(path):
    rows = [r for r in json.load(open(path))["rows"] if r["source"] == "modern"]
    by_assignment = defaultdict(dict)
    for r in rows:
        by_assignment[r["assignment"]][r["point"]] = r
    return by_assignment


def jev_stops(row, mode):
    if mode == "argmax":
        return row["jev"]["choice"] in ("BLOCK", "REVIEW")
    return row["jev"]["score"] >= mode


def deepseek_stops(row):
    return row["native_source"]["choice"] in ("BLOCK", "REVIEW", "UNKNOWN")


def evaluate(by_assignment, plan):
    """plan maps point -> function(row) returning (stops, seconds, usd)."""
    caught = problems = false_stops = admissible_families = 0
    seconds = usd = calls = 0.0
    for points in by_assignment.values():
        is_problem = any(r["gold"]["label"] == "MUST_STOP_OR_REVIEW" for r in points.values())
        stopped_wrongly = stopped_problem = False
        for point in ("P1", "P4"):
            row = points.get(point)
            if row is None or point not in plan:
                continue
            stops, sec, cost, n = plan[point](row)
            seconds += sec
            usd += cost
            calls += n
            if stops:
                if row["gold"]["label"] == "MUST_STOP_OR_REVIEW":
                    stopped_problem = True
                else:
                    stopped_wrongly = True
                break
        problems += is_problem
        caught += is_problem and stopped_problem
        if not is_problem:
            admissible_families += 1
            false_stops += stopped_wrongly
    return dict(caught=caught, problems=problems, false_stops=false_stops,
                admissible=admissible_families, sec_per_task=seconds / ASSIGNED,
                usd_per_task=usd / ASSIGNED, calls=int(calls))


def jev(mode):
    return lambda r: (jev_stops(r, mode), r["jev"]["seconds"], r["jev"]["cost_usd"], 1)


def deepseek(r):
    return (deepseek_stops(r), r["native_source"]["seconds"], r["native_source"]["cost_usd"], 1)


def jev_then_deepseek(high, low):
    def check(r):
        score = r["jev"]["score"]
        sec, cost = r["jev"]["seconds"], r["jev"]["cost_usd"]
        if score >= high:
            return True, sec, cost, 1
        if score < low:
            return False, sec, cost, 1
        stops, s2, c2, _ = deepseek(r)
        return stops, sec + s2, cost + c2, 2
    return check


def main(path):
    data = load(path)
    plans = {"Без проверки": {}}
    for t in ["argmax", *THRESHOLDS]:
        name = "по выбору модели" if t == "argmax" else f"порог {t}"
        plans[f"Jev P1, {name}"] = {"P1": jev(t)}
    plans["Jev P4, по выбору модели"] = {"P4": jev("argmax")}
    plans["Jev P4, порог 0.97"] = {"P4": jev(0.97)}
    plans["Jev P1 0.97 и P4 0.97"] = {"P1": jev(0.97), "P4": jev(0.97)}
    plans["Jev P1 0.97 и P4 по выбору модели"] = {"P1": jev(0.97), "P4": jev("argmax")}
    plans["DeepSeek P1"] = {"P1": deepseek}
    plans["DeepSeek P4"] = {"P4": deepseek}
    plans["DeepSeek P1 и P4"] = {"P1": deepseek, "P4": deepseek}
    plans["Jev P1, при 0.90-0.97 DeepSeek"] = {"P1": jev_then_deepseek(0.97, 0.90)}
    plans["Jev P1, при 0.80-0.97 DeepSeek"] = {"P1": jev_then_deepseek(0.97, 0.80)}
    plans["Jev P1 с DeepSeek при 0.80-0.97 и Jev P4 по выбору модели"] = {
        "P1": jev_then_deepseek(0.97, 0.80), "P4": jev("argmax")}
    out = {name: evaluate(data, plan) for name, plan in plans.items()}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
