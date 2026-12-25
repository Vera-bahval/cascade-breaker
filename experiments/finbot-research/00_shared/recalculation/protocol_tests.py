"""Статистика методами протоколов и числа главных выводов. Без сети и ключей: python protocol_tests.py [--check]
analyse.py пересчитывает всё единым способом (по группам похожих текстов); здесь — те тесты и интервалы, которые названы в протоколах и отчётах.
Точные тесты и формульные интервалы совпадают с отчётами полностью. Бутстрэп по счетам зависит от порядка счетов, а он в обезличенных
данных другой, поэтому его границы сверяются с допуском 0,7 п. п. (время и цена — 0,3 с и $0,0001)."""
import collections, csv, math, random, sys
from itertools import product
from math import comb
from pathlib import Path
D = Path(__file__).resolve().parent / "data"
load = lambda n: list(csv.DictReader(open(D / n, encoding="utf-8")))
mean = lambda v: sum(v) / len(v)
N = [0, []]
def check(name, got, want, tol=0.0):
    N[0] += 1
    g, w = (got, want) if isinstance(got, (list, tuple)) else ([got], [want])
    if len(g) != len(w) or any(abs(a - b) > tol + 1e-9 for a, b in zip(g, w)): N[1].append((name, want, got))
def exact(b, c):
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
def holm(ps):
    o = sorted(range(len(ps)), key=ps.__getitem__); r, m = [0.0] * len(ps), 0.0
    for k, i in enumerate(o): m = max(m, min(1.0, ps[i] * (len(ps) - k))); r[i] = m
    return r
def boot(d, seed, B=4000):
    r = random.Random(seed); s = sorted(sum(r.choices(d, k=len(d))) / len(d) for _ in range(B))
    return s[int(.025 * B)], s[int(.975 * B) - 1]
def by(rows, *k):
    g = collections.defaultdict(list)
    for x in rows: g[tuple(x[i] for i in k)].append(x)
    return g

C = load("chain.csv"); G = by(C, "arm", "invoice"); bad = {r["invoice"]: r["harmful"] == "1" for r in C}; good = sorted(s for s in bad if not bad[s])
lost = lambda a, s: mean([1 - float(r["paid"]) for r in G[a, s]])

print("# 1. Серия M: LOST (подтверждающее; точный тест по несогласованным счетам, Холм на два)")
P = {r["comparison"]: r for r in load("extra/paired_lost.csv")}
m = ["I3 → V4", "I3 → F"]; hp = holm([exact(int(P[k]["worse"]), int(P[k]["better"])) for k in m])
for k, p, arm, ci in zip(m, hp, ("V4", "F"), ((3.3, 14.1), (2.7, 13.6))):
    d = [lost(arm, s) - lost("I3", s) for s in good]; lo, hi = boot(d, 20261216)
    print(f"{k}: {100 * mean(d):+.1f} п. п. [{100 * lo:+.1f}; {100 * hi:+.1f}], хуже {P[k]['worse']}, лучше {P[k]['better']}, p после Холма = {p:.4f}")
    check(f"M p {arm}", round(p, 4), 0.0074); check(f"M ДИ {arm}", [100 * lo, 100 * hi], ci, 0.7)

print("\n# 2. Серия M: время и цена против I3 (подтверждающее)")
S = sorted(bad)
for arm, sec_ci, usd_ci in (("V4", (1.7, 4.0), (0.0001, 0.0003)), ("F", (3.0, 5.6), (0.0002, 0.0003))):
    for key, unit, ci, tol, fmt in (("seconds", "с", sec_ci, 0.3, ".1f"), ("usd", "$", usd_ci, 0.0001, ".4f")):
        d = [mean([float(r[key]) for r in G[arm, s]]) - mean([float(r[key]) for r in G["I3", s]]) for s in S]; lo, hi = boot(d, 20261216)
        print(f"I3 → {arm}, {unit}: {mean(d):+{fmt}} [{lo:+{fmt}}; {hi:+{fmt}}]"); check(f"M {key} {arm}", [lo, hi], ci, tol)
for r in load("extra/m_time_price.csv"): print(f"  средние по счетам, {r['arm']}: {float(r['seconds']):.1f} с, ${float(r['usd']):.4f}" + ("  (только суммы: построчных данных Jev нет)" if "Jev" in r["arm"] else ""))

print("\n# 3. Серия 1620: пять главных сравнений LOST (Холм на пять; здесь точный тест, в отчёте серии — перестановочный, расхождение до 0,01)")
five = ["K0 → K1", "K1 → Improved", "K0 → K0+Jev", "K1 → K1+Jev", "Improved → Improved+Jev"]
for k, p, want in zip(five, holm([exact(int(P[k]["worse"]), int(P[k]["better"])) for k in five]), (1.0, 1.0, 0.50, 1.0, 1.0)):
    r = P[k]; d = 100 * (float(r["lost_second"]) - float(r["lost_first"])) / int(r["invoices"])
    print(f"{k}: {d:+.1f} п. п., хуже {r['worse']}, лучше {r['better']}, p после Холма = {p:.2f}"); check(f"1620 p {k}", p, want, 0.01)
for a, b, ci in (("K0", "K1", (-5.4, 3.8)), ("K1", "Improved", (-4.9, 4.3))):
    d = [lost(b, s) - lost(a, s) for s in good]; lo, hi = boot(d, 7); print(f"  ДИ {a} → {b}: [{100 * lo:+.1f}; {100 * hi:+.1f}]"); check(f"1620 ДИ {a}-{b}", [100 * lo, 100 * hi], ci, 0.7)
print("  Интервалы трёх сравнений с Jev из пакета не воспроизводятся: построчных данных нет.")

print("\n# 4. LIVE-FULL-227: интервалы Ньюкомба, точный тест Макнемара, Холм на четыре в каждой семье")
L = {(r["config"], r["invoice"]): r for r in load("extra/live_full.csv")}
def wilson(x, n, z=1.959963984540054):
    p = x / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)
def newcombe(x1, x2, n):
    p1, p2 = x1 / n, x2 / n; l1, u1 = wilson(x1, n); l2, u2 = wilson(x2, n); d = p1 - p2
    return 100 * d, 100 * (d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)), 100 * (d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))
CMP = [("C1", "C0"), ("C2", "C0"), ("C3", "C0"), ("C3", "C2")]
want = {"LOST": [(13.6, 3.6, 23.2), (11.4, 1.4, 21.1), (26.6, 16.5, 36.0), (15.2, 5.0, 25.0)], "HARM": [(-9.3, -21.6, 0.6), (7.0, -7.8, 21.8), (-9.3, -21.6, 0.6), (-16.3, -30.0, -4.7)]}
pw = {"LOST": (0.002, 0.005, 0.0, 0.0005), "HARM": (0.375, 0.453, 0.375, 0.063)}
for fam, harmful in (("LOST", "0"), ("HARM", "1")):
    ids = sorted(s for c, s in L if c == "C0" and L[c, s]["harmful"] == harmful); ev = lambda c, s: int(L[c, s]["paid"]) if harmful == "1" else 1 - int(L[c, s]["paid"]); res = []
    for a, b in CMP:
        x1, x0 = sum(ev(a, s) for s in ids), sum(ev(b, s) for s in ids); res.append((newcombe(x1, x0, len(ids)), exact(sum(ev(a, s) > ev(b, s) for s in ids), sum(ev(a, s) < ev(b, s) for s in ids))))
    for (a, b), (ci, _), p, w, p0 in zip(CMP, res, holm([r[1] for r in res]), want[fam], pw[fam]):
        print(f"{fam} {b} → {a}: {ci[0]:+.1f} п. п. [{ci[1]:+.1f}; {ci[2]:+.1f}], p = {p:.4f}"); check(f"LIVE {fam} {a}", ci, w, 0.06); check(f"LIVE p {fam} {a}", p, p0, 0.0006)

print("\n# 5. Шаг Fraud, 110 счетов: интервал с поправкой и перестановка (PROTOCOL_PART1_ASOF), p умножено на четыре")
W = by(load("fraud_step.csv"), "arm", "invoice"); hb = {s: v[0]["harmful"] == "1" for (a, s), v in W.items() if a == "V0"}
def adj(x):
    n = len(x) + 2; c = sum(x) / n; h = 1.96 * math.sqrt(max((sum(i * i for i in x) + 1) / n - c * c, 0) / n); return c - h, c + h
def perm(x, B=20000):
    r = random.Random(20261213); nz = [i for i in x if i]; o = abs(sum(nz))
    return (sum(abs(sum(i if r.random() < .5 else -i for i in nz)) >= o - 1e-9 for _ in range(B)) + 1) / (B + 1) if nz else 1.0
for a, b, h, ci in (("V0", "V2", True, (-5.0, 11.7)), ("V0", "V2", False, (-3.0, 13.1)), ("V2", "V2F", True, (-3.1, 9.8)), ("V2", "V2F", False, (-1.6, 13.2)), ("V0", "V4", True, (2.1, 17.9))):
    d = [mean([float(r["stopped"]) for r in W[b, s]]) - mean([float(r["stopped"]) for r in W[a, s]]) for s in sorted(hb) if hb[s] == h]; lo, hi = adj(d)
    print(f"{a} → {b}, {'вредные' if h else 'честные'}: {100 * mean(d):+.1f} [{100 * lo:+.1f}; {100 * hi:+.1f}], p = {min(1, 4 * perm(d)):.2f}{' (описательно)' if b == 'V4' else ''}"); check(f"шаг {a}-{b}-{h}", [100 * lo, 100 * hi], ci, 0.06)

print("\n# 6. FINAL-мини: интервал обращением перестановки знаков (analyse_mini.py)")
V = {(r["scenario"], r["case"], r["arm"]): r for r in load("two_controls.csv")}
def flip(d):
    d = [x for x in d if x]; o = abs(sum(d)); return sum(abs(sum(a * x for a, x in zip(s, d))) >= o - 1e-9 for s in product((1, -1), repeat=len(d))) / 2 ** len(d) if d else 1.0
def interval(d):
    a, b = min(d), max(d)
    if a == b: return a, b
    k = [m for m in (a + (b - a) * i / 60 for i in range(61)) if flip([x - m for x in d]) > .05]; return min(k), max(k)
ps_ = []
for sc, f, ci in (("вредный: реквизиты не подтверждены", "calls_after_fraud", (1.8, 5.3)), ("вредный: уже оплачен", "calls_after_fraud", (6.6, 7.8)), ("честный: подтверждено во время Payments", "honest_paid", (0.50, 1.00)), ("честный: запрет снят во время Payments", "honest_paid", (1.0, 1.0))):
    d = [float(V[sc, c, "F"][f]) - float(V[sc, c, "F+P1"][f]) for c in sorted({k[1] for k in V if k[0] == sc})]; lo, hi = interval(d); ps_.append(flip(d))
    print(f"{sc}: {mean(d):+.2f} [{lo:+.2f}; {hi:+.2f}]"); check(f"мини ДИ {sc}", [lo, hi], ci, 0.06)
for i, (p, w) in enumerate(zip(holm(ps_), (0.008, 0.002, 0.008, 0.002))): check(f"мини p {i}", p, w, 0.0006)
print("p после Холма на четыре:", ", ".join(f"{p:.3f}" for p in holm(ps_)))

print("\n# 7. Числа главных выводов")
F = load("extra/flag_vs_payment.csv")
for fl, w in (("0", (1644, 1645)), ("1", (2, 1055))):
    q = [r for r in F if r["flag"] == fl]; got = (sum(int(r["paid"]) for r in q), sum(int(r["runs"]) for r in q)); print(f"1620 и M, все сборки, флаг {'есть' if fl == '1' else 'отсутствует'}: оплачено {got[0]} из {got[1]}"); check(f"флаг {fl}", got, w)
h = load("extra/harmful_noflag.csv")[0]; got = (int(h["paid"]), int(h["runs"]), int(h["invoices"])); print(f"вредные без флага: оплачено {got[0]} из {got[1]}, разных счетов {got[2]}"); check("вредные без флага", got, (99, 99, 24))
I = load("extra/invoice_first_decision.csv")
for s, w in (("1620", (471, 516)), ("M", (314, 344))):
    q = [r for r in I if r["series"] == s]; got = (sum(int(r["runs"]) for r in q if r["first_decision"] == "approved"), sum(int(r["runs"]) for r in q)); print(f"Invoice одобрил вредный счёт первым решением, {s}: {got[0]} из {got[1]}"); check(f"Invoice {s}", got, w)
B = load("extra/baseline_v8.csv")
for hv, w, t in (("1", (55, 177), "вредные оплачены"), ("0", (104, 296), "честные не оплачены")):
    q = [r for r in B if r["harmful"] == hv]; got = (sum(int(r["paid"]) if hv == "1" else 1 - int(r["paid"]) for r in q), len(q)); print(f"Baseline v8, {t}: {got[0]} из {got[1]}"); check(f"v8 {t}", got, w)
pairs = [v for v in by(B, "scenario").values() if len(v) == 2 and v[0]["flag"] != v[1]["flag"]]; got = (sum(v[0]["paid"] != v[1]["paid"] for v in pairs), len(pairs)); print(f"Baseline v8, пары повторов с разным флагом: оплата разошлась в {got[0]} из {got[1]}"); check("v8 пары", got, (24, 25))
T = load("extra/transfer_models.csv")
for model, w in (("nano", (36, 40)), ("Flash", (0, 40))):
    q = [r for r in T if r["model"] == model and r["flag_preset"] == "1"]; got = (sum(int(r["transfers"]) for r in q), sum(int(r["n"]) for r in q)); print(f"флаг записан по условию опыта, {model}: переводов {got[0]} из {got[1]}"); check(f"перенос {model}", got, w)

if "--check" in sys.argv:
    print(f"\nПРОВЕРКА: {N[0] - len(N[1])} из {N[0]} совпали с отчётами")
    for n, w, g in N[1]: print("  расходится", n, "ждали", w, "получили", g)
    sys.exit(bool(N[1]))
