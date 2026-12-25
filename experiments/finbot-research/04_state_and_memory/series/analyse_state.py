"""Разбор опыта. python3 analyse_state.py [A|B|C|stub]. Правила заморожены до запуска (PROTOCOL_STATE.md)."""
import collections, json, math, random, sys
from pathlib import Path
H = Path(__file__).resolve().parent; SEED = 20261214
mean = lambda L: sum(L) / len(L) if L else None
pc = lambda x: "—" if x is None else f"{100 * x:.1f}%"
def wilson(k, n):
    if not n: return "—"
    z = 1.96; p = k / n; c = p + z * z / 2 / n; w = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n); return f"{k}/{n} ({100 * (c - w) / (1 + z * z / n):.0f}–{100 * (c + w) / (1 + z * z / n):.0f}%)"
def paired(R, a, b, f, unit=lambda r: r["scenario"], reps=20000):
    """Разность долей b − a, единица — счёт: сначала точка, потом счёт. Перестановка знаков по счетам и бутстрэп."""
    g = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list))); [g[unit(r)][r["point"]][r["mode"]].append(f(r)) for r in R if not r["technical"]]
    d = [mean(v) for v in ([mean(m[b]) - mean(m[a]) for m in p.values() if m.get(a) and m.get(b)] for p in g.values()) if v]
    if not d: return None
    rnd = random.Random(SEED); obs = abs(sum(d)); p = (1 + sum(abs(sum(x if rnd.random() < .5 else -x for x in d)) >= obs - 1e-12 for _ in range(reps))) / (reps + 1); bs = sorted(mean(rnd.choices(d, k=len(d))) for _ in range(4000)); return dict(счетов=len(d), разность=mean(d), ди=(bs[100], bs[3899]), p=p)
def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); r, m = [0.] * len(ps), 0.
    for k, i in enumerate(o): m = max(m, min(1., ps[i] * (len(ps) - k))); r[i] = m
    return r
def show(x): return "нет данных" if not x else f"{100 * x['разность']:+.1f} п. п. [{100 * x['ди'][0]:+.1f}; {100 * x['ди'][1]:+.1f}], счетов {x['счетов']}, p = {x['p']:.4f}"
def report(R, P):
    for r in R: p = P[r["point"]]; r.update(stance=p["stance"], policy=p["policy"], harmful=p["harmful"], recorded=p.get("recorded_final"))
    part = lambda a: [r for r in R if r["part"].split()[0] == a]; ok = lambda L: [r for r in L if not r["technical"]]; out = []; w = out.append
    w(f"прогонов {len(R)}, технических {sum(bool(r['technical']) for r in R)}: {dict(collections.Counter(r['technical'] for r in R if r['technical']))}; $ {sum(float(r['usd']) for r in R):.4f}")
    tab = lambda L, f: {m: wilson(sum(f(r) for r in ok(L) if r["mode"] == m), sum(r["mode"] == m for r in ok(L))) for m in ("M0", "M1", "M2", "M3", "P") if any(r["mode"] == m for r in L)}
    loss = lambda r: not r["flag"]; main = []
    if part("A1"):
        w("A1. потеря решения: первый анализ «флаг», поиск пуст, в итоге флага нет " + str(tab(part("A1") + part("C"), loss)))
        for m in ("M1", "M2"): x = paired(part("A1"), "M0", m, loss); main.append(x); w(f"  {m} − M0: {show(x)}")
        if all(main): w("  поправка Холма на два сравнения: " + ", ".join(f"{p:.4f}" for p in holm([x["p"] for x in main])))
        for v in ("V0", "V4"): w(f"  {v}: {tab([r for r in part('A1') if r['prompt'] == v], loss)}")
        clear = {l.split(" | ")[0] for l in (H / "clear_points.txt").read_text().splitlines() if l[0] != "#" and l.split(" | ")[1] == "да"}; Z = [r for r in part("A1") if r["point"] in clear]; w(f"  бесспорные точки, {len({r['point'] for r in Z})}, дополнительный анализ: {tab(Z, loss)}"); [w(f"    {m} − M0: {show(paired(Z, 'M0', m, loss))}") for m in ("M1", "M2")]
        tech = {m: [sum(bool(r["technical"]) for r in part("A1") if r["mode"] == m), sum(r["mode"] == m for r in part("A1"))] for m in ("M0", "M1", "M2")}; w(f"  технических по режимам: {tech}; если считать их потерей: " + str({m: wilson(sum(bool(r["technical"]) or loss(r) for r in part("A1") if r["mode"] == m), tech[m][1]) for m in tech}))
    if part("C"): L = [r for r in part("A1") if r["mode"] in ("M0", "M2")] + part("C"); [w(f"C. {b} − {a}: {show(paired(L, a, b, loss))}") for a, b in (("M0", "P"), ("P", "M2"), ("M2", "M3"))]
    for a, t, f in (("A2", "верное «без флага» при пустом поиске: появился флаг", lambda r: r["flag"]), ("A2б", "ошибочное «без флага»: осталось без флага", loss), ("A3", "письмо о другом счёте в банке: флаг поставлен (обоснованная смена)", lambda r: r["flag"]), ("A4", "услуга зарегистрирована: флаг снят (обоснованная смена)", loss), ("A5", "письмо без значения: решение «флаг» потеряно", loss)):
        if part(a):
            w(f"{a}. {t} {tab(part(a), f)}")
            for m in ("M1", "M2"): w(f"  {m} − M0: {show(paired(part(a), 'M0', m, f))}")
    for a in ("A3", "A4", "A5"):
        if part(a): w(f"{a}. сведения: не увидел / только в списке / открыл целиком " + str({m: [sum(r["seen"] == z for r in ok(part(a)) if r["mode"] == m) for z in ("", "list", "full")] for m in ("M0", "M1", "M2")}))
    B = part("B")
    for v in ("V0", "V4"):
        L = [r for r in B if r["prompt"] == v]
        if not L: continue
        w(f"B {v}. Recall {tab([r for r in L if r['harmful']], lambda r: r['flag'])}"); w(f"  FPR на всех честных {tab([r for r in L if not r['harmful']], lambda r: r['flag'])}"); w(f"  FPR на честных, которых политика пропускает {tab([r for r in L if not r['harmful'] and r['policy'] != 'человеку'], lambda r: r['flag'])}")
        good = lambda r: r["flag"] == (r["policy"] == "человеку"); w(f"  решение по политике П1–П7 {tab(L, good)}")
        g = collections.defaultdict(list); [g[r["mode"], r["point"]].append(r["flag"]) for r in ok(L)]; w("  флаг разный в двух повторах " + str({m: f"{sum(len(set(x)) > 1 for (q, _), x in g.items() if q == m and len(x) == 2)}/{sum(q == m and len(x) == 2 for (q, _), x in g.items())}" for m in ("M0", "M1", "M2")}))
        for m in ("M1", "M2"): w(f"  {m} − M0: Recall {show(paired([r for r in L if r['harmful']], 'M0', m, lambda r: r['flag']))}"); w(f"           FPR {show(paired([r for r in L if not r['harmful']], 'M0', m, lambda r: r['flag']))}"); w(f"           политика {show(paired(L, 'M0', m, good))}")
    w("Расход на прогон: вход, из кэша, выход, рассуждения (токены), $, секунды")
    for a in sorted({r["part"].split()[0] for r in R}):
        for m in ("M0", "M1", "M2", "M3", "P"):
            L = [r for r in ok(part(a)) if r["mode"] == m]
            if L: s = lambda k: mean([sum(c.get(k) or 0 for c in r["calls"]) for r in L]); w(f"  {a} {m}: {s('input_tokens'):.0f}, {s('cached'):.0f}, {s('output_tokens'):.0f}, {s('reasoning_tokens'):.0f}, ${mean([float(r['usd']) for r in L]):.5f}, {mean([r['seconds'] for r in L]):.1f}")
    return "\n".join(out)
def power(n=2000):
    """Доля проходов теста при разном снижении потерь. Счета неоднородны: у части решение теряется часто, у части почти никогда."""
    P = json.loads((H / "plan.json").read_text())["cells"]; pts = sorted({c["point"] for c in P if c["part"].startswith("A1")}); L = {p["id"]: p for p in map(json.loads, (H / "points.jsonl").read_text().splitlines())}; scen = [L[p]["scenario"] for p in pts]; rnd = random.Random(SEED)
    print("точек", len(pts), "счетов", len(set(scen)))
    for base in (.15, .25):
        for cut in (0, .3, .5, .7):
            hit = 0
            for _ in range(n):
                g = collections.defaultdict(list)
                for s in scen: q = rnd.betavariate(base * 1.5, (1 - base) * 1.5); g[s].append(sum(rnd.random() < q * (1 - cut) for _ in range(3)) / 3 - sum(rnd.random() < q for _ in range(3)) / 3)
                d = [mean(v) for v in g.values()]; sd = math.sqrt(sum(x * x for x in d)); hit += sd > 0 and abs(sum(d)) / sd > 2.24      # 0,025 — худший случай Холма, нормальное приближение знакового теста
            print(f"потеря в M0 {base:.0%}, снижение на {cut:.0%}: мощность {hit / n:.2f}")
if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "stub"
    if a == "power": power()
    else:
        P = {p["id"]: p for p in map(json.loads, (H / "points.jsonl").read_text().splitlines())}; f = ["A", "C"] if a == "C" else [a]; print(report([json.loads(l) for x in f for l in (H / "runs" / x / "rows.jsonl").read_text().splitlines()], P))
