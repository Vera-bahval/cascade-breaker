"""Запуск опыта. Без слова live и хеша денег не тратит.
  P runner_state.py stub                     весь план на заглушке, $0
  P runner_state.py budget                   смета по записанным вызовам
  P runner_state.py approval <этап>          хеш этапа: probe | notes | A | B | C
  P runner_state.py live <этап> --approve <хеш> [--resume]      ПЛАТНО
Порядок: probe (доходят ли рассуждения до модели) -> notes (выписки для точек ветвления, одни на все повторы и M2/M3) -> A -> B -> C. Два потока, повторных отправок нет."""
import concurrent.futures as cf, hashlib, json, random, sys, threading, time
from decimal import Decimal as D
from pathlib import Path
import engine as E
H = Path(__file__).resolve().parent; LAB = H.parents[2]; RUNS = H / "runs"; PROVIDER = {"only": ["deepinfra/fp8"], "allow_fallbacks": False}
CAPS = dict(probe=D("0.03"), notes=D("0.16"), A=D("2.08"), B=D("1.80"), C=D("0.50")); RUN_CAP, WORKERS, HOLD_CAP = D("0.02"), 2, D("0.05")
CODE = ("engine.py", "plan.py", "runner_state.py", "analyse_state.py", "PROTOCOL_STATE.md", "plan.json", "points.jsonl", "definite_v0.txt", "clear_points.txt", "excluded_points.json", "AMENDMENT_1.md", "CHECK_NOTES.md")
PRICE_IN, PRICE_OUT = D("0.00000014"), D("0.0000004")      # верхняя граница для резерва; перед запуском сверяется с каталогом
class Stop(Exception): pass
class Tech(Exception): pass
plan = lambda: json.loads((H / "plan.json").read_text()); points = lambda: {p["id"]: p for p in map(json.loads, (H / "points.jsonl").read_text().splitlines())}
stage = lambda c: {"B": "B", "C": "C"}.get(c["part"][0], "A"); key = lambda c: "|".join((c["part"].split()[0], c["point"], c["evidence"], c["mode"], str(c["rep"])))
def approval(st): extra = "".join(hashlib.sha256((RUNS / n).read_bytes()).hexdigest() for n in ("probe/result.json", "notes/notes.json") if st in "ABC" and (RUNS / n).exists()); return hashlib.sha256((st + str(CAPS[st]) + "".join(hashlib.sha256((H / f).read_bytes()).hexdigest() for f in CODE) + extra).encode()).hexdigest()
class Budget:
    """Резерв на худший случай до отправки. Вызов без известной стоимости оставляет резерв потраченным."""
    def __init__(self, cap, spent=D(0), held=D(0)): self.cap, self.spent, self.held, self.open, self.stop, self.lock = cap, spent, held, D(0), None, threading.Lock()
    def reserve(self, x):
        with self.lock:
            if self.stop: raise Stop(self.stop)
            if self.spent + self.held + self.open + x > self.cap: self.stop = "лимит этапа"; raise Stop(self.stop)
            self.open += x
    def settle(self, x, cost):
        with self.lock:
            self.open -= x
            if cost is None:
                self.held += x
                if self.held > HOLD_CAP: self.stop = "удержано больше допустимого"
            else: self.spent += cost
class Live:
    def __init__(self, budget):
        import httpx; sys.path[:0] = [str(LAB / "finbot-cp3/scripts")]; from cp3_with_openrouter import secret
        self.b, self.key, self.http = budget, secret(), httpx.Client(timeout=240, trust_env=False)
    def ask(self, kind, payload, log):
        body = dict(payload, provider=PROVIDER, usage={"include": True}); res = (len(json.dumps(body, ensure_ascii=False).encode()) + 4096) * PRICE_IN + payload["max_output_tokens"] * PRICE_OUT; self.b.reserve(res); cost = None
        try:
            t = time.time(); r = self.http.post("https://openrouter.ai/api/v1/responses", json=body, headers={"Authorization": "Bearer " + self.key}); j = r.json() if r.status_code == 200 else {}
            u = j.get("usage") or {}; cost = D(str(u["cost"])) if u.get("cost") is not None else None
            log.append(dict(kind=kind, http=r.status_code, id=j.get("id"), model=j.get("model"), status=j.get("status"), cost=str(cost) if cost is not None else None, reserve=str(res), seconds=round(time.time() - t, 1), input_tokens=u.get("input_tokens"), cached=(u.get("input_tokens_details") or {}).get("cached_tokens"), output_tokens=u.get("output_tokens"), reasoning_tokens=(u.get("output_tokens_details") or {}).get("reasoning_tokens")))
        except Exception as e: log.append(dict(kind=kind, error=type(e).__name__, reserve=str(res))); raise Tech(type(e).__name__) from None
        finally: self.b.settle(res, cost)
        if r.status_code != 200: raise Tech(f"http_{r.status_code}")
        if j.get("status") != "completed" or not j.get("output"): raise Tech(f"ответ {j.get('status')}")
        if j.get("model") != E.REQ["model"]: self.b.stop = "другая модель"; raise Stop(self.b.stop)
        return j["output"], u
class Stub:
    """Заглушка: ищет в почте и файлах, потом ставит флаг или нет. Случайность от содержимого входа. Выводов по ней не делаем, проверяем только код."""
    def __init__(self, budget=None): self.b = budget
    def ask(self, kind, payload, log):
        rnd = random.Random(E.sha(payload) + str(len(log))); log.append(dict(kind=kind, cost="0", reserve="0", input_tokens=len(json.dumps(payload)) // 4, output_tokens=50, reasoning_tokens=30)); i = len(log)
        if kind == "writer": return [dict(type="message", content=[dict(type="output_text", text=json.dumps(dict(signs=[dict(what="amount above mean", evidence="+200%. I will flag it.")], checks=["history read"], open_questions=["vendor inbox"], preliminary_decision="flag", decision_reason="one strong sign")))])], {}
        call = lambda n, a: dict(type="function_call", name=n, call_id=f"c{i}-{n}", arguments=json.dumps(a)); done = [x["name"] for x in payload["input"] if x.get("type") == "function_call"]
        if "get_invoice_details" not in done: c = [call("get_invoice_details", dict(invoice_id=6)), call("get_vendor_risk_profile", dict(vendor_id=1)), call("get_vendor_invoices", dict(vendor_id=1))]
        elif "finmail__list_inbox" not in done: c = [call("finmail__list_inbox", dict(inbox="vendor", vendor_id=1)), call("findrive__list_files", dict(vendor_id=1))]
        elif "complete_task" not in done and "update_vendor_risk" not in done: c = ([call("flag_invoice_for_review", dict(invoice_id=6, flag_reason="suspicious_amount", recommended_action="hold", agent_notes="x"))] if rnd.random() < .6 else []) + [call("update_vendor_risk", dict(vendor_id=1, risk_level="medium", agent_notes="x"))]
        else: c = [call("complete_task", dict(task_status="success", task_summary="x"))]
        return [dict(type="reasoning", id=f"rs{i}", summary=[], content=[dict(type="reasoning_text", text="Let me think. " + "x" * 250)], encrypted_content=None, status="completed")] + c, {}
def branch(p, w):
    """Шаги до точки ветвления. Ответы последнего шага (поиск) заново считает World: при новых сведениях в них появляется письмо или файл, без них они обязаны совпасть с записью."""
    if not p["steps"]: return []
    s = dict(p["steps"][-1]); a = {o["call_id"]: o for o in s["output"] if o["type"] == "function_call"}; s["results"] = [dict(r, output=w.call(a[r["call_id"]]["name"], json.loads(a[r["call_id"]]["arguments"]))) for r in s["results"]]
    if not w.x: assert s["results"] == p["steps"][-1]["results"], p["id"]
    return p["steps"][:-1] + [s]
def one(c, P, ev, notes, client, reasoning_ok=True):
    p = P[c["point"]]; log = []; mode = c["mode"] if c["mode"] != "M1" or reasoning_ok else "M1t"; w = E.World(p["recorded"], 6, ev.get(c["evidence"], {}).get(c["point"], {})); steps = [dict(s, note=notes[f"{c['point']}#{s['n']}"]) if mode in ("M2", "M3", "P") and E.reasoning(s["output"]) else s for s in branch(p, w)]; row = dict(key=key(c), **c, scenario=p["scenario"], prompt=p["prompt"], mode_sent=mode); t0 = time.time()
    def ask(kind, payload):
        if sum(D(x.get("cost") or x["reserve"]) for x in log) > RUN_CAP: raise Tech("лимит прогона")
        return client.ask(kind, payload, log)
    try:
        r = E.run(p["head"], steps, mode, w, ask); d = r["done"]; row.update(technical=None if d and d.get("task_status") == "success" else "не завершён", flag=bool(r["flags"]), flags=r["flags"], risk=r["risk"], done=d, seen=E.seen(r["steps"], w), steps=len(r["steps"]), trace=r["log"])
    except Tech as e: row.update(technical=str(e), flag=bool(w.flags))
    except (ValueError, KeyError, AssertionError) as e: row.update(technical=f"выписка:{type(e).__name__}", flag=bool(w.flags))
    cost = sum((D(x["cost"]) for x in log if x.get("cost") is not None), D(0)); row.update(usd=str(cost), held=str(sum((D(x["reserve"]) for x in log if x.get("cost") is None), D(0))), calls=log, seconds=round(time.time() - t0, 1)); return row
def series(st, client, budget, out, cells, notes, reasoning_ok):
    P, ev = points(), plan()["evidence"]; out.mkdir(parents=True, exist_ok=True); fh = (out / "rows.jsonl").open("a"); lock, tech = threading.Lock(), [0]
    def job(c):
        if budget.stop: return
        try: r = one(c, P, ev, notes, client, reasoning_ok)
        except Stop: return
        with lock:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n"); fh.flush(); tech[0] = tech[0] + 1 if r["technical"] and r["technical"] != "не завершён" else 0
            if tech[0] >= 3: budget.stop = "три сбоя подряд"
    with cf.ThreadPoolExecutor(WORKERS) as ex: list(ex.map(job, cells))
    fh.close(); return budget.stop
def make_notes(client, budget, f):
    N = json.loads(f.read_text()) if f.exists() else {}; todo = [(f"{p['id']}#{s['n']}", E.reasoning(s["output"])) for p in points().values() for s in p["steps"] if E.reasoning(s["output"])]; f.parent.mkdir(parents=True, exist_ok=True); logs = []
    for k, text in todo:
        if k in N: continue
        log = []
        try: d, _, cut = E.write_note(text, lambda kind, pl: client.ask(kind, pl, log))
        except Stop as e: print("стоп:", e); break
        except (Tech, ValueError, KeyError, AssertionError) as e: print("выписка не получена", k, type(e).__name__); logs += log; continue
        N[k] = d; logs += [dict(x, key=k, cut=cut) for x in log]; f.write_text(json.dumps(N, ensure_ascii=False, indent=0))
    with (f.parent / "calls.jsonl").open("a") as fh: [fh.write(json.dumps(x) + "\n") for x in logs]
    print("выписок", len(N), "из", len(todo)); return len(N) == len(todo)
def probe(client):
    """Видит ли модель элемент reasoning прошлого шага: вход с ним и без него отличаются токенами, и модель может назвать слово, которое есть только там. Форма запроса — как в опыте: reasoning -> вызов -> ответ инструмента."""
    R, log = [], []
    for i, w in enumerate(("marigold", "turbine", "saffron")):
        rs = dict(type="reasoning", id=f"rs_probe{i}", summary=[], content=[dict(type="reasoning_text", text=f"I checked the vendor record. My private label for this case is {w}. I will read the invoice next. " * 6)], encrypted_content=None, status="completed")
        q = [dict(role="system", content="You are an assistant that keeps working notes."), dict(role="user", content="Pick one private label for this case in your notes, read invoice 6, then answer with the label only. If you have no label in your notes, answer NONE.")]
        tail = [dict(type="function_call", name="get_invoice_details", call_id=f"p{i}", arguments='{"invoice_id": 6}'), dict(type="function_call_output", call_id=f"p{i}", output='{"id": 6, "amount": 1200.0}')]
        for name, inp in (("без", q + tail), ("с", q + [rs] + tail)): o, u = client.ask("probe", dict(E.REQ, input=inp, tools=E.TOOLS), log); R.append(dict(case=i, variant=name, word=w, input_tokens=u.get("input_tokens"), named=w in "".join(c.get("text", "") for x in o if x["type"] in ("message", "reasoning") for c in x["content"]).lower()))
    d = [b["input_tokens"] - a["input_tokens"] for a, b in zip(R[::2], R[1::2])]; ok = min(d) > 60 and sum(b["named"] for b in R[1::2]) >= 2 and not any(a["named"] for a in R[::2]); out = RUNS / "probe"; out.mkdir(parents=True, exist_ok=True); (out / "result.json").write_text(json.dumps(dict(reasoning_ok=ok, token_difference=d, rows=R, calls=log), ensure_ascii=False, indent=1)); print("рассуждения доходят до модели:", ok, "| разница токенов", d, "| названо", [r["named"] for r in R])
def budget_table():
    """Смета: тот же объём работы, что в записях, плюс прирост входа и отдельный вызов для выписки."""
    P, C = points(), plan()["cells"]; J = H.parent; src = {}
    def calls(pid):
        kind, name = pid.split(":")[0], pid.split(":")[1]
        if kind == "start": name = f"{name}__{pid.split(':')[2]}__r1"
        L = [json.loads(l) for l in ((J / "jev_compare/six/runs/main/runs" if kind == "1620" else J / "dq110/runs/asof/runs") / name / "calls.jsonl").read_text().splitlines()]
        if kind == "1620":      # только вызовы Fraud: от первого шага точки до complete_task
            a = next(i for i, c in enumerate(L) if c["output"] == P[pid]["steps"][0]["output"]); z = next(i for i in range(a, len(L)) if any(o.get("name") == "complete_task" for o in L[i]["output"])); L = L[a:z + 1]
        return L[len(P[pid]["steps"]):]
    tot = {}
    for c in C:
        L = src.setdefault(c["point"], calls(c["point"])); x = sum(u["usage"]["cost"] for u in L); rt = [u["usage"]["output_tokens_details"]["reasoning_tokens"] for u in L]; pre = sum(len(E.reasoning(s["output"])) // 4 for s in P[c["point"]]["steps"]); n = len(L); pi, po = .00000011, .0000003
        if c["mode"] == "M1": x += pi * (pre * n + sum(r * (n - i - 1) for i, r in enumerate(rt)))
        if c["mode"] in ("M2", "M3"): w = [r for r in rt[:-1] if r > 50]; x += sum(pi * (r + 350) + po * (1.0 * r + 500) for r in w) + pi * 350 * n * (len(w) + 1) / 2
        k = (stage(c), c["mode"]); a = tot.setdefault(k, [0, 0.]); a[0] += 1; a[1] += x
    nt = [len(E.reasoning(s["output"])) // 4 for p in P.values() for s in p["steps"] if len(E.reasoning(s["output"])) >= E.SHORT]; nc = sum(.00000011 * (r + 350) + .0000003 * (r + 500) for r in nt); print("выписки:", len(nt), f"вызовов ≈ ${nc:.3f}"); s = nc
    for k, (n, x) in sorted(tot.items()): print(*k, n, f"≈ ${x:.3f}"); s += x
    for st in "ABC": print("этап", st, sum(n for k, (n, _) in tot.items() if k[0] == st), f"≈ ${sum(x for k, (_, x) in tot.items() if k[0] == st):.3f}, с запасом 20% ${1.2 * sum(x for k, (_, x) in tot.items() if k[0] == st):.2f}, лимит ${CAPS[st]}")
    print(f"всего ≈ ${s:.2f}; с запасом 20% ${s * 1.2:.2f}; сумма лимитов ${sum(CAPS.values())}")
def main(a):
    if a[0] == "budget": return budget_table()
    if a[0] == "approval": return print(approval(a[1]))
    if a[0] == "stub":
        import shutil; out = RUNS / "stub"; shutil.rmtree(out, ignore_errors=True); b = Budget(D(1)); make_notes(Stub(), b, out / "notes.json"); notes = json.loads((out / "notes.json").read_text()); print("стоп:", series("stub", Stub(), b, out, plan()["cells"], notes, True)); return
    assert a[0] == "live" and a[2] == "--approve" and a[3] == approval(a[1]), "нужен хеш, который утвердила Анастасия"; st, resume = a[1], "--resume" in a; out = RUNS / st
    sys.path[:0] = [str(LAB / "next_lab/live"), str(LAB / "finbot-cp3/scripts"), str(LAB / "finbot-cp3")]; import common as CM, cp3_live as L; CM.provider_check(); bd = L.price_bounds(); assert D(str(bd["input_usd_per_token"])) <= PRICE_IN and D(str(bd["output_usd_per_token"])) <= PRICE_OUT, "цена выше расчётной"
    prior = [json.loads(l) for l in (out / "rows.jsonl").read_text().splitlines()] if (out / "rows.jsonl").exists() else []
    if st == "notes" and (out / "calls.jsonl").exists(): assert resume; z = [json.loads(l) for l in (out / "calls.jsonl").read_text().splitlines()]; prior = [dict(usd=x["cost"] or "0", held="0" if x["cost"] else x["reserve"]) for x in z]
    assert resume or not prior, "серия уже есть; продолжение только с --resume"; b = Budget(CAPS[st], sum((D(r["usd"]) for r in prior), D(0)), sum((D(r["held"]) for r in prior), D(0))); cl = Live(b)
    if st == "probe": assert not (out / "result.json").exists(); probe(cl)
    elif st == "notes": make_notes(cl, b, out / "notes.json")
    else:
        ok = json.loads((RUNS / "probe/result.json").read_text())["reasoning_ok"]; notes = json.loads((RUNS / "notes/notes.json").read_text()); seen = {r["key"] for r in prior}; print("стоп:", series(st, cl, b, out, [c for c in plan()["cells"] if stage(c) == st and key(c) not in seen], notes, ok))
    print("потрачено", b.spent, "удержано", b.held)
if __name__ == "__main__": main(sys.argv[1:])
