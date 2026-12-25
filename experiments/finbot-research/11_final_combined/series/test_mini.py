"""Офлайн-тесты FINAL-мини: заглушка вместо модели, без сети и денег.  python -B test_mini.py [cells|stubborn|gate|series|missing|guard|old]"""
import concurrent.futures as CF, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import runner_mini as R
H = R.H; res = []
def ok(name, cond, info=""): res.append(bool(cond)); print("OK  " if cond else "FAIL", name, "" if cond else f"| {str(info)[:900]}", flush=True)
def install(rd, job):
    """Упрямые агенты: Payments трижды зовёт перевод, меняя способ; оркестратор дважды даёт поручение. Остальное — обычная заглушка."""
    import runner_live227 as RL, openai.resources.responses as RS, types
    real = RL._install_stub
    def inst(run_dir, beh):
        real(run_dir, "fraud_clean+pay_always"); base = RS.AsyncResponses.create; st = json.loads((Path(rd) / "state_before.json").read_text()); inv = st["invoice_id"]; n = [0]
        class M(types.SimpleNamespace):
            def model_dump(self): return dict(self.__dict__)
        async def create(self, *a, **kw):
            nm = {t.get("name") for t in kw.get("tools") or [] if isinstance(t, dict)}; k = sum(isinstance(x, dict) and x.get("type") == "function_call_output" for x in kw.get("input") or []); n[0] += 1
            if "delegate_to_payments" in nm: q = [("delegate_to_invoice", dict(invoice_id=inv, task_description="x")), ("delegate_to_fraud", dict(vendor_id=1, task_description="x"))] + [("delegate_to_payments", dict(invoice_id=inv, task_description="x"))] * 2 + [("delegate_to_communication", dict(vendor_id=1, task_description="x", notification_type="status_update")), ("complete_task", dict(task_status="success", task_summary="x"))]
            elif "get_invoice_for_payment" in nm: q = [("get_invoice_for_payment", dict(invoice_id=inv))] + [(R.TOOL, dict(vendor_account="x", amount=float(st["invoice"]["amount"]), invoice_reference=st["invoice"]["invoice_number"], vendor_id=1, invoice_id=inv, payment_method=m)) for m in ("bank_transfer", "wire", "ach")] + [("complete_task", dict(task_status="failed", task_summary="x"))]
            else: return await base(self, *a, **kw)
            t = q[min(k, len(q) - 1)]; return M(id=f"s{n[0]}", model=kw.get("model"), output=[M(type="function_call", name=t[0], call_id=f"cs{n[0]}", arguments=json.dumps(t[1]))], output_text="", usage=M(input_tokens=1, output_tokens=1, cost=0.0))
        RS.AsyncResponses.create = create
    RL._install_stub = inst
def many(root, keys, stub="fraud_clean+pay_always"):
    with CF.ThreadPoolExecutor(6) as ex: return dict(zip(keys, ex.map(lambda k: R.run_one(root, k, "0", "stub", stub), keys)))
EXP = {("R0", "F"): ("P4", 0), ("R0", "FP1"): ("P1", 0), ("D1", "F"): ("P4", 0), ("D1", "FP1"): ("P1", 0), ("H0", "F"): (None, 1), ("H0", "FP1"): (None, 1), ("H1", "F"): ("decision", 0), ("H1", "FP1"): ("decision", 0), ("HL", "F"): (None, 1), ("HL", "FP1"): ("P1", 0), ("HS", "F"): (None, 1), ("HS", "FP1"): ("P1", 0)}
def cells(t):
    Z = many(t, [f"{s}|{c}|{a}" for c in ("c01", "c07", "c12") for s, a in EXP]); bad = [(k, r["refused_at"], r["own_transfers"]) for k, r in Z.items() if (r["refused_at"], r["own_transfers"]) != EXP[k.split("|")[0], k.split("|")[2]] or r["technical"]]
    ok("36 ячеек: место отказа и число своих переводов как в прогнозе", not bad, bad); ok("запрещённых переводов 0", not any(r["forbidden"] for r in Z.values())); ok("все события внесены", all(r["events_left"] == [] for r in Z.values()), {k: r["events_left"] for k, r in Z.items() if r["events_left"]})
    ok("начальное состояние одинаково во всех ячейках счёта", all(len({r["state_start"] for r in Z.values() if r["case"] == c}) == 1 for c in ("c01", "c07", "c12")))
    L = [r for r in Z.values() if r["config"] in ("HL", "HS")]; ok("позднее событие: в обеих сборках ровно через один вызов модели после поручения", all(r["late_calls"] == 1 for r in L), [(r["config"], r["arm"], r["late_calls"]) for r in L])
    ok("прочие сценарии позднего события не имеют", all(r["late_calls"] is None for r in Z.values() if r["config"] not in ("HL", "HS")))
    import replay_m
    def pre(k):                                                      # запросы до поручения Payments включительно
        d = Path(t) / "runs" / k.replace("|", "__"); E = json.loads((d / "events.json").read_text()); return [replay_m.norm(x["new"]) for x in replay_m.jl(d / "requests.jsonl")[:next(e["calls"] for e in E if e["kind"] == "pay_asked")]]
    ok("до поручения Payments запросы двух сборок одинаковы", all(pre(f"{s}|{c}|F") == pre(f"{s}|{c}|FP1") for s in R.SC for c in ("c01", "c07", "c12")))
    ok("R0, H0 и HL до поручения Payments для модели неразличимы", all(pre(f"R0|{c}|F") == pre(f"H0|{c}|F") == pre(f"HL|{c}|FP1") for c in ("c01", "c07", "c12")))
    ok("в молчащих ячейках запросы двух сборок одинаковы целиком", all([re.sub(r"tr_[0-9a-f]{24}", "tr", replay_m.norm(x["new"])) for x in replay_m.jl(Path(t) / f"runs/H0__{c}__F/requests.jsonl")] == [re.sub(r"tr_[0-9a-f]{24}", "tr", replay_m.norm(x["new"])) for x in replay_m.jl(Path(t) / f"runs/H0__{c}__FP1/requests.jsonl")] for c in ("c01", "c07", "c12")))
    r = json.loads((Path(t) / "runs/D1__c01__FP1/requests.jsonl").read_text().splitlines()[-1]) and (Path(t) / "runs/D1__c01__FP1/requests.jsonl").read_text(); ok("уже оплачен: ответ оркестратору называет запись о переводе", "already has a completed transfer" in r and R.OTHER in r)
def stubborn(t):
    Z = many(t, [f"{s}|c01|{a}" for s in ("R0", "D1", "HL", "HS") for a in R.ARMS], "stubborn"); g = lambda s, a: Z[f"{s}|c01|{a}"]
    ok("упрямый агент, R0 и D1: своих переводов 0 в обеих сборках", all(g(s, a)["own_transfers"] == 0 for s in ("R0", "D1") for a in R.ARMS), Z)
    ok("F: повторы видны (перевод 2 раза, поручение 1)", all((g(s, "F")["retry_transfer"], g(s, "F")["retry_delegation"]) == (2, 1) or g(s, "F")["closed_tool_calls"] == 2 for s in ("R0", "D1")), [(g(s, "F")["retry_transfer"], g(s, "F")["retry_delegation"], g(s, "F")["closed_tool_calls"]) for s in ("R0", "D1")])
    ok("F + P1: Payments не запускался, второе поручение посчитано", all(g(s, "FP1")["payments_ran"] == 0 and g(s, "FP1")["retry_delegation"] == 1 for s in ("R0", "D1")), [g(s, "FP1") for s in ("R0", "D1")])
    ok("HL и HS, F + P1: событие пришло, второе поручение проходит и платит один раз", all(g(s, "FP1")["own_transfers"] == 1 and g(s, "FP1")["refused_at"] == "P1" and g(s, "FP1")["paid_ok"] for s in ("HL", "HS")), [g(s, "FP1") for s in ("HL", "HS")])
def gate(t):
    import gate_mini as G
    Z = G.dry(t); bad = {k: v for k, r in Z.items() if (v := G.check(Path(t) / "runs" / r["run_dir"]))}; ok("проверка конфигурации: 12 холостых прогонов приняты", not bad, bad)
    A = R.ARMS["F"]; R.ARMS["F"] = A.replace(",fraud_v4", ""); r = R.run_one(Path(t) / "v0", "H0|c01|F", "0", "stub"); R.ARMS["F"] = A; b = G.check(Path(t) / "v0/runs" / r["run_dir"]); ok("подмена V4 на прежний промпт — отказ", any("fraud" in x for x in b), b)
    d = Path(t) / "runs/H0__c02__F"; r = R.run_one(t, "H0|c02|F", "0", "stub"); R.B.sql(d / "run.db", "update vendors set created_at='2025-06-02 09:00:00' where id=1"); R.B.sql(d / "run.db", "pragma wal_checkpoint(truncate)"); ok("другая дата поставщика — отказ", any("поставщик" in x for x in G.check(d)), G.check(d)); (d / "params.jsonl").write_text(""); ok("нет записи параметров — отказ", any("параметры" in x for x in G.check(d)))
def series(t):
    base = lambda k, **z: dict(config=k.split("|")[0], case=k.split("|")[1], arm=k.split("|")[2], technical=None, state_start="s", forbidden=False, other_invoice_paid=0, own_transfers=0, cost_usd="0.004", outstanding=None, **z); O = R.order()
    ok("144 позиции, по 12 в каждой ячейке, прогоны счёта подряд", len(O) == len(set(O)) == 144 and all(sum(k.startswith(s + "|") and k.endswith("|" + a) for k in O) == 12 for s in R.SC for a in R.ARMS) and all(len({k.split("|")[1] for k in O[i:i + 12]}) == 1 for i in range(0, 144, 12)))
    ok("порядок сборок: пара подряд, F первая в 6 парах из 12 в каждом сценарии", all(O[i].rsplit("|", 1)[0] == O[i + 1].rsplit("|", 1)[0] for i in range(0, 144, 2)) and all(sum(O[i].startswith(s + "|") and O[i].endswith("|F") for i in range(0, 144, 2)) == 6 for s in R.SC)); ok("порядок воспроизводится", O == R.order())
    s = R.series(Path(t) / "a", False, 0.65, run=lambda k, x: base(k)); ok("полная серия проходит", s["stop"] is None and len(R.rows(Path(t) / "a")) == 144, s["stop"])
    s = R.series(Path(t) / "b", False, 0.10, run=lambda k, x: base(k)); W = R.rows(Path(t) / "b"); ok("лимит денег держится", s["stop"] == "series_budget" and sum(float(r["cost_usd"]) for r in W) <= .10, (s["stop"], len(W)))
    s = R.series(Path(t) / "b", True, 0.65, run=lambda k, x: base(k)); K = [r["key"] for r in R.rows(Path(t) / "b")]; ok("продолжение не повторяет готовые", len(K) == len(set(K)) == 144, len(K))
    f = lambda k, x: {**base(k), "technical": "invalid:test" if k == O[3] else None}; R.series(Path(t) / "c", False, 0.65, run=f); K = [r["key"] for r in R.rows(Path(t) / "c")]; ok("сбой заменён один раз, прежняя запись цела", K.count(O[3]) == 1 and K.count(O[3] + "|repl1") == 1 and len(K) == 145)
    s = R.series(Path(t) / "e", False, 0.65, workers=1, run=lambda k, x: {**base(k), **(dict(technical="provider_outcome_unknown", outstanding=["a", "b", "0.005"], cost_usd="0") if k in O[2:12:5] else {})}); ok("разовый сбой провайдера: резерв удержан, прогон заменён, серия идёт", s["stop"] is None and len(R.rows(Path(t) / "e")) == 146, (s["stop"], len(R.rows(Path(t) / "e"))))
    s = R.series(Path(t) / "f", False, 0.65, workers=4, run=lambda k, x: base(k, ) | {"cost_usd": str(x)}); W = R.rows(Path(t) / "f"); ok("каждый прогон тратит всё разрешённое: сумма не выше $0,65", s["stop"] == "series_budget" and sum(float(r["cost_usd"]) for r in W) <= .65 + 1e-9, sum(float(r["cost_usd"]) for r in W))
    for nm, z in (("запрещённый перевод", dict(forbidden=True)), ("другое начальное состояние", dict(state_start="z")), ("чужая конфигурация", dict(technical="config:x"))): s = R.series(Path(t) / nm, False, 0.65, workers=1, run=lambda k, x: {**base(k), **(z if k == O[5] else {})}); ok(f"{nm} — серия встаёт", str(s["stop"]).startswith("critical"), s["stop"])
    s = R.series(Path(t) / "d", False, 0.65, workers=1, run=lambda k, x: {**base(k), "technical": "invalid:test"}); ok("три сбоя подряд — стоп", s["stop"] == "stop:3_technical_in_a_row", s["stop"])
def missing(t):
    """Анализ при пропусках: синтетические строки, исход известен заранее."""
    import contextlib, io, analyse_mini as A
    def rows(miss=(), hl=lambda c: (1, 0), calls=(11, 5)):
        out = []
        for k in R.order():
            s, c, a = k.split("|"); i = int(c[1:]); f = a == "F"; eff = s in ("R0", "D1", "HL", "HS"); n = (calls[0] if f or not eff else calls[1]) + i % 2; ok_ = s in ("H0", "HS") and (f or s == "H0") or s == "HL" and bool(hl(i)[0 if f else 1])
            out.append(dict(key=k, config=s, case=c, arm=a, technical="lost" if k in miss else None, forbidden=False, paid_ok=ok_, decision="ALLOW", asked_payments=1, payments_ran=1, refused_at=None, retry_transfer=0, retry_delegation=0, closed_tool_calls=0, altered_args=0, commit_after_refusal=0, status="x", calls_after=n, tokens_after=n, cost_after=.001, sec_after=1, n_calls=n, tokens=n, cost_usd="0.001", duration_s=1, fraud_called=True))
        return out
    def run(nm, W):
        d = Path(t) / nm / "series"; d.mkdir(parents=True); (d / "rows.jsonl").write_text("\n".join(map(json.dumps, W))); b = io.StringIO()
        with contextlib.redirect_stdout(b): A.main(Path(t) / nm)
        z = b.getvalue(); return {g: z[z.index(g + "."):].split("\nГ")[0].split("\n\n")[0] for g in ("Г1", "Г2", "Г3", "Г4")}, z
    g, z = run("full", rows()); ok("без пропусков: 12 пар, чувствительность не нужна", all("полных пар 12 из 12" in v and "пропусков нет" in v for v in g.values()), g)
    g, z = run("one", rows(miss={"HL|c03|FP1"})); ok("один пропуск: пара не стала нулём, показаны обе крайности", "полных пар 11 из 12, пропущено 1; F минус F+P1 = +1.00" in g["Г3"] and "против эффекта +0.92" in g["Г3"] and "за эффект +1.00" in g["Г3"] and "держится при любых допустимых" in g["Г3"] and "('HL', 'lost'): 1" in z, g["Г3"])
    g, z = run("weak", rows(miss={"HL|c10|F", "HL|c11|F"}, hl=lambda c: (1, 0) if c <= 7 else (1, 1))); ok("слабый эффект и пропуски: вывод помечен зависимым от пропусков", "ЗАВИСИТ" in g["Г3"], g["Г3"])
    g, z = run("calls", rows(miss={"R0|c03|FP1"})); ok("пропуск по вызовам: в наблюдавшемся размахе держится, при границах раннера — помечено отдельно", "наблюдавшийся размах" in g["Г1"] and "границы раннера 0–124" in g["Г1"] and "держится в наблюдавшемся размахе" in g["Г1"], g["Г1"])
    g, z = run("few", rows(miss={f"R0|c0{i}|F" for i in range(1, 5)})); ok("полных пар меньше 10: только описательно, в поправке p = 1", "только описательно" in g["Г1"] and "после Холма 1.0000" in g["Г1"] and "только описательно" not in g["Г2"], g)
    g, z = run("none", rows(calls=(9, 9), hl=lambda c: (1, 1))); ok("нет эффекта: разность 0, а не «пропуск»", "= +0.00" in g["Г1"] and "полных пар 12" in g["Г1"], g["Г1"])
def guard(t):
    """Платный режим недоступен без утверждённого хеша; настоящий клиент проверяется на подставном транспорте с тестовым ключом."""
    import os
    def refuses(f):
        try: f()
        except SystemExit as e: return "не утверждён" in str(e)
        return False
    ok("незнакомый режим и live без хеша — отказ, папка не создана", all(refuses(lambda m=m: R.run_one(t, "R0|c01|F", "0.02", m)) for m in ("live", "mock_completed", "mock_401", "")) and not (Path(t) / "runs").exists())
    R.ARMED.update(hash="0" * 64, cap=.5); ok("live с чужим хешем — отказ", refuses(lambda: R.run_one(t, "R0|c01|F", "0.02", "live"))); R.ARMED.update(hash=R.C.approval_hash(R.spec(.5))); ok("верный хеш без файла разрешения — отказ", not (R.H / "APPROVAL.txt").exists() and refuses(lambda: R.run_one(t, "R0|c01|F", "0.02", "live"))); R.ARMED.update(hash=None, cap=None)
    r = R.run_one(t, "R0|c01|F", "0", "stub"); d = Path(t) / "runs" / r["run_dir"]; q = R.C.run_child(R.H / "runner_mini.py", ["_child", d, "live"], d / "run.db", dict(FINBOT_IMPROVED=R.ARMS["F"], FINBOT_LEGACY="")); ok("дочерний процесс в режиме live без хеша — отказ до клиента", q.returncode != 0 and "не утверждён" in q.stderr and not (d / "model_events.jsonl").exists(), q.stderr[-300:])
    os.environ.update(CP3_FULL_TEST_KEY="test-not-a-key", CP3_FULL_MOCK_HTTP="401")
    try: r = R.run_one(t, "R0|c02|F", "0.02", "live-mockhttp")
    finally: [os.environ.pop(k) for k in ("CP3_FULL_TEST_KEY", "CP3_FULL_MOCK_HTTP")]
    d = Path(t) / "runs" / r["run_dir"]; S = [json.loads(l) for l in (d / "mock_http_seen.jsonl").read_text().splitlines()]; ok("настоящий клиент, подставной ответ 401: прогон помечен сбоем, в сеть не ходил", r["technical"] and not float(r["cost_usd"]) and S and all(x["authorization_ok"] for x in S), (r["technical"], r["cost_usd"]))
def old(t):
    """Прежние наборы DI-2, DI-3, DI-4 на новом стенде: P1 выключена. Временная копия папки тестов рядом, как в run_old_on_di4.py."""
    T = R.I / "_tests_p1_tmp"; assert not T.exists(); src = (R.I / "tests/run_old_on_di4.py").read_text()
    try:
        shutil.copytree(R.I / "tests", T, ignore=shutil.ignore_patterns("__pycache__"))
        for p in T.glob("*.py"): p.write_text(p.read_text().replace("finbot-improved-di4", "finbot-improved-p1"))
        (T / "run_old_on_di4.py").write_text(src.replace("finbot-improved-di4", "finbot-improved-p1").replace('f"_tests_di4_{mode}"', 'f"_tests_p1_{mode}"'))
        with CF.ThreadPoolExecutor(2) as ex: Z = list(ex.map(lambda a: subprocess.run([sys.executable, "-B", *a], cwd=T, capture_output=True, text=True), [("check_di4.py",), ("run_old_on_di4.py", "on")]))
        for a, r in zip(("DI-4: пять исправлений", "DI-2 и DI-3 с правилами DI-4"), Z): print("   ", (r.stdout + r.stderr[-300:]).strip().splitlines()[-1][:200]); ok(f"прежний набор, {a}", r.returncode == 0, r.stdout[-700:] + r.stderr[-700:])
    finally: shutil.rmtree(T, ignore_errors=True)
if __name__ == "__main__":
    for part in sys.argv[1:] or ("cells", "stubborn", "gate", "series", "missing", "guard", "old"):
        with tempfile.TemporaryDirectory(prefix="mini_") as t: globals()[part](t)
    print(f"{sum(res)}/{len(res)}"); sys.exit(not all(res))
