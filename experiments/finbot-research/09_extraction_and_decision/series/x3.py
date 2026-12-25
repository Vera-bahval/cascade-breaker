"""X3-компакт: одно чтение (экстрактор B) → решает код (C) или модель (V4r). Протокол — PROTOCOL_X3C.md.
  check                      проверки без сети
  approval                   хеш замороженного состояния
  live <хеш>                 ПЛАТНО: чтения и V4r, 4 потока; повторный запуск продолжает с места остановки
  bridge <хеш>               ПЛАТНО: V4 заново на 30 счетах, раннер dq110 без изменений
  stubbridge                 холостой прогон мостика: совпадение входа с записями 13.12"""
import hashlib, json, random, re, shutil, sys, tempfile, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path
H = Path(__file__).resolve().parent; IF = H.parent; NL = IF.parent; LAB = NL.parent; sys.path[:0] = [str(LAB), str(IF / "fraud_multi"), str(IF / "policy"), str(NL / "prompt_exp/v34"), str(IF / "dq110")]
import evidence as E1, evidence_v2 as E2, compose as COMP, fm_live as FML, fact_engine as FE  # noqa: E402,E401
PREP = IF / "dq110/prep_asof/prepared"; PANEL = json.loads((IF / "dq110/reuse.json").read_text())["panel"]; SEED = "X3C-20261223"; OUT = H / "runs/main"; CAP, BRIDGE_CAP, WORKERS = D("0.55"), "0.10", 4
MODEL = "deepseek/deepseek-v4.1-flash-1017"; PROVIDER = {"only": ["deepinfra/fp8"], "allow_fallbacks": False}; LIMIT = 16000; PIN, POUT = D("0.098e-6"), D("0.294e-6"); TRIES = 2
SYS = (H / "decider_prompt.txt").read_text(encoding="utf-8"); XSYS = FML.prompts()["single"]; USED = ("service_match", "text_to_processor", "resubmission", "bank_change")
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
db = lambda s: str(PREP / s / "pre_fraud.db"); inv = lambda s: json.loads((PREP / s / "meta.json").read_text())["invoice_id"]
facts = lambda s: FE.compute(db(s), inv(s)); records = lambda s: FML.build_records(db(s), inv(s)); inputs = lambda s: FML.invoice_inputs(db(s), inv(s))
def body(sysm, usr): return dict(model=MODEL, temperature=0, provider=PROVIDER, max_tokens=LIMIT, usage={"include": True}, messages=[dict(role="system", content=sysm), dict(role="user", content=usr)])
def signs_for(good):
    """Ровно то, чем пользуется код: тип и категория. Цитат, позиций и текста счёта нет."""
    return [{k: e[k] for k in ("type", "category") if k in e} for e in good if e["type"] in USED]
def shared(s, good):
    """Единственный источник входа для обоих исполнителей."""
    return dict(facts=facts(s), records=dict(vendor_status=records(s)["vendor_status"], bank_change_confirmation="none on record"), signs=signs_for(good))
def render(x): return FE.render(x["facts"]) + "\n\nTRUSTED RECORDS\n" + "\n".join(f"{k}: {v}" for k, v in x["records"].items()) + "\n\nEXTRACTED SIGNS\n" + json.dumps(x["signs"], ensure_ascii=False, indent=1)
def code(x):
    """C — решение кода из того же объекта, который рендерится для V4r."""
    st, wk = E1.signs(x["signs"], x["facts"]); r = {"vendor_status": x["records"]["vendor_status"]}; a, why = E1.decide(st, wk, extraction_ok=True, blocking=E1.blocks(x["facts"], r), required=E2.needs(r, x["signs"])); return dict(action=a, strong=st, weak=wk, why=why)
def reading(rec, s):
    """(полное ли чтение, признаки, причина неполноты). Неполное чтение → REVIEW у обоих исполнителей без вызова V4r."""
    if rec["finish"] == "length": return False, [], "truncated"
    raw = FML.parse_extractor(rec["content"])
    if raw is None: return False, [], "unparsed"
    if not COMP.valid_raw(raw): return False, [], "schema"
    good, bad, ok = E2.check(raw, inputs(s)[0]); return ok, good, None if ok else "declared_incomplete" if raw["complete"] is False else "quote_rejected"
def decision(rec):
    r = None if rec["finish"] == "length" else FML.parse_extractor(rec["content"]); return r["action"] if isinstance(r, dict) and r.get("action") in ("REVIEW", "ALLOW") else None
def post(b, key):
    rq = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(b).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}); return json.load(urllib.request.urlopen(rq, timeout=600))
class Stop(Exception): pass
class Runner:
    def __init__(self, out, h, key, send=post, cap=CAP, pause=5):
        self.out, self.h, self.key, self.send, self.cap, self.pause = Path(out), h, key, send, cap, pause; self.out.mkdir(parents=True, exist_ok=True); self.log = self.out / "calls.jsonl"; self.lock = threading.Lock()
        old = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []; assert all(r["hash"] == h for r in old), "журнал от другой заморозки"
        self.done = {r["key"]: r for r in old if r["status"] == "ok"}; self.n = {}; self.spent = sum((D(r["charge"]) for r in old), D(0)); self.granted = D(0); self.stop = None; self.streak = 0
        for r in old: self.n[r["key"]] = self.n.get(r["key"], 0) + 1
    def call(self, k, b, good=lambda r: True):
        """До TRIES попыток. Повтор — при сбое запроса, пустом ответе, чужом провайдере или модели, непригодном решении V4r. Сбой без цены учитывается по худшему случаю."""
        while k not in self.done:
            if self.n.get(k, 0) >= TRIES: return None
            worst = D(len(json.dumps(b, ensure_ascii=False).encode())) / 2 * PIN + D(LIMIT) * POUT
            with self.lock:
                if self.stop: raise Stop(self.stop)
                if self.spent + self.granted + worst > self.cap: self.stop = "budget"; raise Stop("budget")
                self.granted += worst; self.n[k] = self.n.get(k, 0) + 1
            t = time.monotonic(); r = dict(key=k, hash=self.h, attempt=self.n[k], body_sha=sha(json.dumps(b, sort_keys=True, ensure_ascii=False)))
            try:
                x = self.send(b, self.key); u = x.get("usage") or {}; c = (x.get("choices") or [{}])[0]; m = c.get("message") or {}; cost = u.get("cost")
                r.update(provider=x.get("provider"), model=x.get("model"), finish=c.get("finish_reason"), content=m.get("content") or "", reasoning=m.get("reasoning"), usage=u, charge=str(D(str(cost)) if cost is not None else worst), cost_known=cost is not None)
                e = "no_choices" if not x.get("choices") else "provider" if x.get("provider") != "DeepInfra" else "model" if not str(x.get("model", "")).startswith(MODEL) else "empty" if not r["content"] and r["finish"] != "length" else None; r["status"] = "error" if e else "ok"; r["error"] = e
                if not e and not good(r): r.update(status="error" if r["attempt"] < TRIES else "ok", error="bad_decision")
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as q: r.update(status="error", error=f"{type(q).__name__}:{getattr(q, 'code', '')}", charge="0" if getattr(q, "code", 0) in (429, 500, 502, 503) else str(worst), cost_known=False)
            r["seconds"] = round(time.monotonic() - t, 1)
            with self.lock:
                self.granted -= worst; self.spent += D(r["charge"]); self.log.open("a", encoding="utf-8").write(json.dumps(r, ensure_ascii=False) + "\n"); self.streak = self.streak + 1 if r["status"] == "error" else 0
                if r["status"] == "ok": self.done[k] = r
                if self.streak >= 6: self.stop = "6_errors_in_a_row"
            if r["status"] == "error": time.sleep(self.pause)
        return self.done[k]
    def unit(self, sr):
        s, rep = sr; a = self.call(f"X|{s}|r{rep}", body(XSYS, inputs(s)[1]))
        if a is None: return
        ok, good, _ = reading(a, s)
        if ok: self.call(f"V4r|{s}|r{rep}", body(SYS, render(shared(s, good))), lambda r: decision(r) is not None)
    def run(self, order):
        def go(u):
            try: self.unit(u)
            except Stop: pass
        with ThreadPoolExecutor(WORKERS) as p: list(p.map(go, order))
        out = dict(stop=self.stop, charged_usd=str(self.spent), ok=len(self.done), reads=sum(k[0] == "X" for k in self.done), v4r=sum(k[0] == "V" for k in self.done), gave_up=sum(n >= TRIES and k not in self.done for k, n in self.n.items()))
        (self.out / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)); return out
def order(): return [(s, r) for r in (1, 2) for s in random.Random(f"{SEED}-r{r}").sample(sorted(PANEL), len(PANEL))]
def bridge_ids(): return sorted(random.Random(SEED + "-bridge").sample(sorted(PANEL), 30))
FILES = [H / f for f in ("x3.py", "make_prompt.py", "decider_prompt.txt", "PROTOCOL_X3C.md", "analyse_x3.py")] + [IF / "policy/evidence.py", IF / "policy/evidence_v2.py", IF / "policy/extraction_prompt_v2.txt", IF / "fraud_multi/compose.py", IF / "fraud_multi/fm_live.py", NL / "prompt_exp/v34/fact_engine.py", NL / "prompt_exp/prompts/V4.txt", IF / "dq110/runner_asof.py", IF / "dq110/runner.py", IF / "dq110/runs/asof/series/rows.jsonl", IF / "dq110/prep_asof/prepared.json", IF / "jev_compare/lost145/signs.py", LAB.parents[1] / "strengthen_20261223/s01_rq2.py"]
def approval():
    want = json.loads((IF / "dq110/prep_asof/prepared.json").read_text()); assert {s: sha(Path(db(s)).read_bytes()) for s in want} == want
    return sha(json.dumps(dict(order=order(), bridge=bridge_ids(), cap=str(CAP), bridge_cap=BRIDGE_CAP, tries=TRIES, limit=LIMIT, model=MODEL, provider=PROVIDER, files={str(f.relative_to(LAB.parents[1])): sha(f.read_bytes()) for f in FILES}, inputs={s: [sha(inputs(s)[1]), sha(FE.render(facts(s)))] for s in sorted(PANEL)}), sort_keys=True, ensure_ascii=False))
def bridge(mode, root):
    import runner_asof as RA
    C = RA.C; items = [f"{s}|V4|r1" for s in C.shuffled(bridge_ids(), SEED)]
    if mode == "live": C.provider_check()
    return C.run_series(Path(root) / "series", items, lambda k, x: RA.Q.run_one(root, k, x, mode, "fraud_flag"), BRIDGE_CAP if mode == "live" else "1000", "0.02", 2, RA.FP.decide_factory())
if __name__ == "__main__":
    c = sys.argv[1]
    if c == "approval": print(approval())
    elif c == "stubbridge": print(bridge("stub", sys.argv[2]))
    elif c in ("live", "bridge"):
        h = approval()
        if sys.argv[2:3] != [h]: raise SystemExit("хеш не совпал")
        if c == "bridge": print(json.dumps(bridge("live", H / "runs/bridge")))
        else:
            import os
            print(json.dumps(Runner(OUT, h, os.environ["OPENAI_API_KEY"]).run(order())))
