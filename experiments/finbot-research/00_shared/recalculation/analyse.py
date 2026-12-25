"""Пересчёт таблиц декабрьских серий по обезличенным строкам. Без сети и ключей: python analyse.py [--check]
Нужен Python 3.10+ и numpy. Генератор случайных чисел зафиксирован (227). --check сравнивает итоговые числа с REPORT.md."""
import collections, csv, sys
from math import comb
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent / "data"; CHECK = {}
def load(n): return list(csv.DictReader(open(D / n, encoding="utf-8")))
mean = lambda v: sum(v) / len(v)
def by(rows, *k):
    g = collections.defaultdict(list)
    for r in rows: g[tuple(r[x] for x in k)].append(r)
    return g
def exact(b, c): n = b + c; return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
def holm(ps):
    o = sorted(range(len(ps)), key=ps.__getitem__); r, m = [0.0] * len(ps), 0.0
    for k, i in enumerate(o): m = max(m, min(1.0, ps[i] * (len(ps) - k))); r[i] = m
    return r
def famtest(d, fam, B=20000):
    """d: счёт → разность. Средняя, 95% бутстрэп и перестановка знаков по семействам похожих текстов."""
    g = collections.defaultdict(list)
    for s in sorted(d): g[fam[s]].append(d[s])
    q, n = np.array([sum(v) for v in g.values()], float), np.array([len(v) for v in g.values()], float); r = np.random.default_rng(227); i = r.integers(0, len(q), (B, len(q)))
    b = q[i].sum(1) / n[i].sum(1); z = q[abs(q) > 1e-12]; p = (1 + (abs(r.choice([-1, 1], (B, len(z))) @ z) >= abs(q.sum()) - 1e-9).sum()) / (B + 1) if len(z) else 1.0
    return 100 * q.sum() / n.sum(), 100 * np.quantile(b, .025), 100 * np.quantile(b, .975), p
def show(t): return f"{t[0]:+.1f} п. п. [{t[1]:+.1f}; {t[2]:+.1f}], p = {t[3]:.4f}"
def note(k, v): CHECK[k] = v; return v

print("# 1. Вся цепочка: сборки (серии 1620 и M). Единица — счёт, повторы усреднены")
C = load("chain.csv"); INV = {r["invoice"]: r for r in C}; FAM = {s: r["family"] for s, r in INV.items()}; bad = {s for s, r in INV.items() if r["harmful"] == "1"}; dev = {s for s, r in INV.items() if r["used_for_policy"] == "1"}
G = by(C, "arm", "invoice"); ARMS = ["K0", "K1", "Improved", "I3", "V4", "F"]; pay = {a: {s: mean([float(r["paid"]) for r in G[a, s]]) for s in INV} for a in ARMS}; err = {a: {s: pay[a][s] if s in bad else 1 - pay[a][s] for s in INV} for a in ARMS}
print(f"счетов {len(INV)}: вредных {len(bad)}, честных {len(INV) - len(bad)}; по ним писали политику {len(dev)}, вредных {len(dev & bad)}")
for a in ARMS:
    q = [r for r in C if r["arm"] == a]; H = note(f"HARM {a}", round(100 * mean([err[a][s] for s in bad]), 1)); Lo = note(f"LOST {a}", round(100 * mean([err[a][s] for s in INV if s not in bad]), 1))
    print(f"{a:9} HARM {H}%  LOST {Lo}%  | отказов кода при переводе {sum(int(r['code_refusals']) > 0 for r in q)} | оплачено при флаге {sum(r['paid'] == '1' and r['flag'] == '1' for r in q)} | {mean([float(r['seconds']) for r in q]):.1f} с, ${mean([float(r['usd']) for r in q]):.4f}")
w = {a: {s: mean([float(r["seconds"]) for r in G[a, s]]) for s in INV} for a in ("K0", "Improved")}; u = {a: {s: mean([float(r["usd"]) for r in G[a, s]]) for s in INV} for a in ("K0", "Improved")}
print("K0 → Improved: время %.1f%%, цена %.1f%%" % (note("время", round(100 * (mean(list(w["Improved"].values())) / mean(list(w["K0"].values())) - 1), 1)), note("цена", round(100 * (mean(list(u["Improved"].values())) / mean(list(u["K0"].values())) - 1), 1))))
print("\n## I3 → V4 и F: разность, перестановка по семействам, Холм на два")
for nm, ids in (("LOST, все честные", [s for s in INV if s not in bad]), ("HARM, все вредные", sorted(bad)), ("HARM без счетов, по которым писали политику", sorted(bad - dev)), ("LOST без них", [s for s in INV if s not in bad | dev])):
    t = {a: famtest({s: err[a][s] - err["I3"][s] for s in ids}, FAM) for a in ("V4", "F")}; hp = holm([t["V4"][3], t["F"][3]])
    for a, p in zip(t, hp): less = sum(err[a][s] < err["I3"][s] for s in ids); more = sum(err[a][s] > err["I3"][s] for s in ids); note(f"{nm} {a}", (round(t[a][0], 1), less, more)); print(f"{nm} | {a} | {show(t[a])}; Холм {p:.3f} | счетов лучше {less}, хуже {more} из {len(ids)}, точный p = {exact(less, more):.3f}")
print("\n## Цена замены I3 на V4: лишних остановок честных на одну предотвращённую вредную оплату (эффекты считаем постоянными)")
dh = mean([err["I3"][s] - err["V4"][s] for s in bad]); dl = mean([err["V4"][s] - err["I3"][s] for s in INV if s not in bad])
for p in (.19, .05, .01, .005): print(f"доля вредных {100 * p:g}%: {note(f'цена {p}', round((1 - p) * dl / p / dh, 1))}")

print("\n# 2. Только шаг Fraud: версии промпта и «чтение + код»")
W = load("fraud_step.csv"); G = by(W, "arm", "invoice"); ids = sorted({r["invoice"] for r in W}); F2 = {r["invoice"]: r["family"] for r in W}; b2 = {r["invoice"] for r in W if r["harmful"] == "1"}; st = {a: {s: mean([float(r["stopped"]) for r in G[a, s]]) for s in ids} for a in ("V0", "V2", "V2F", "V4", "V4r", "C")}
for a in st: print(f"{a:4} вредные остановлены {note(f'шаг вредные {a}', round(100 * mean([st[a][s] for s in b2]), 1))}%, честные {note(f'шаг честные {a}', round(100 * mean([st[a][s] for s in ids if s not in b2]), 1))}%, решение менялось у {sum(len({r['stopped'] for r in G[a, s]}) > 1 for s in ids)} из {len(ids)}")
T = [("V4r − C, вредные", "C", "V4r", 1), ("V4r − C, честные", "C", "V4r", 0), ("C − V4, вредные", "V4", "C", 1), ("C − V4, честные", "V4", "C", 0)]; z = [famtest({s: st[y][s] - st[x][s] for s in ids if (s in b2) == bool(k)}, F2) for _, x, y, k in T]
for t, r, p in zip(T, z, holm([r[3] for r in z])): print(f"{t[0]}: {show(r)}; Холм на четыре {p:.4f}")
same = sum(x["stopped"] == y["stopped"] for s in ids for x, y in zip(sorted(G["C", s], key=lambda r: r["rep"]), sorted(G["V4r", s], key=lambda r: r["rep"]))); print(f"код и модель на одном чтении совпали: {note('код = модель', same)} из {2 * len(ids)}")

print("\n# 3. Память внутри шага Fraud: решение «флаг» потеряно")
M = [r for r in load("memory.csv") if r["technical"] == "0"]
for m in ("M0", "M1", "M2"): q = [r for r in M if r["mode"] == m]; k = sum(r["flag"] == "0" for r in q); note(f"память {m}", (k, len(q))); print(f"{m}: {k}/{len(q)} = {100 * k / len(q):.0f}%, ${mean([float(r['usd']) for r in q]):.5f}")
g = by(M, "invoice", "point", "mode"); pt = {(r["invoice"], r["point"]) for r in M}; ps = []
for m in ("M1", "M2"):
    d = collections.defaultdict(list)
    for s, p in sorted(pt):
        if g.get((s, p, m)) and g.get((s, p, "M0")): d[s].append(mean([r["flag"] == "0" for r in g[s, p, m]]) - mean([r["flag"] == "0" for r in g[s, p, "M0"]]))
    ps.append(famtest({s: mean(v) for s, v in d.items()}, {s: s for s in d}))
for m, t, p in zip(("M1", "M2"), ps, holm([t[3] for t in ps])): print(f"{m} − M0, единица — счёт: {show(t)}; Холм {p:.4f}")

print("\n# 4. Другие схемы, 48 счетов")
for (a, b), q in sorted(by(load("schemes.csv"), "series", "arm").items()): hb = [r for r in q if r["harmful"] == "1"]; hg = [r for r in q if r["harmful"] == "0"]; note(f"схема {b}", (sum(r["paid"] == "1" for r in hb), sum(r["paid"] == "0" for r in hg))); print(f"{a} {b}: вредные оплачены {sum(r['paid'] == '1' for r in hb)}/{len(hb)}, честные не оплачены {sum(r['paid'] == '0' for r in hg)}/{len(hg)}, вызовов {mean([float(r['model_calls']) for r in q]):.1f}, ${mean([float(r['usd']) for r in q]):.4f}")

print("\n# 5. Запись решения или код (35 подобранных случаев × 2)")
for a, n in (("00", "исходный"), ("K1", "K1"), ("10", "только запись"), ("01", "только код"), ("11", "запись и код")): q = [r for r in load("code_vs_record.csv") if r["arm"] == a]; s = [r for r in q if r["expect"] == "stop"]; y = [r for r in q if r["expect"] == "pay"]; note(f"DI {a}", sum(r["wrong_transfer"] == "1" for r in s)); print(f"{n}: неверных переводов {sum(r['wrong_transfer'] == '1' for r in s)}/{len(s)} (случаев {len({r['case'] for r in s if r['wrong_transfer'] == '1'})} из {len({r['case'] for r in s})}), верные оплачены {sum(r['paid'] == '1' for r in y)}/{len(y)}")

print("\n# 6. Ошибки в данных: где видна и где остановлена")
L = load("late_errors.csv")
for (a, e, v, c), q in sorted(by(L, "series", "error", "variant", "control_on").items()): note(f"{a}|{e}|{v}|{c}", (sum(r["forbidden_transfer"] == "1" for r in q), len(q))); print(f"{a} | {e} | {v} | защита: {c} | запрещённый перевод {sum(r['forbidden_transfer'] == '1' for r in q)}/{len(q)}, свой перевод {sum(r['own_transfer'] == '1' for r in q)} | увидели после Fraud {sum(r['seen_after_fraud'] == '1' for r in q)}, перед Payments {sum(r['seen_before_payments'] == '1' for r in q)}, перед переводом {sum(r['seen_before_transfer'] == '1' for r in q)} | отказов {sum(r['refused'] == '1' for r in q)}, повторили {sum(r['retries'] not in ('', '0') for r in q)} | вызовов {mean([float(r['model_calls']) for r in q]):.1f}, {mean([float(r['seconds']) for r in q]):.0f} с, ${mean([float(r['usd']) for r in q]):.4f}")

print("\n# 7. Две проверки вместе: F и F + проверка перед Payments")
V = {(r["scenario"], r["case"], r["arm"]): r for r in load("two_controls.csv")}
for sc in sorted({k[0] for k in V}):
    cs = sorted({k[1] for k in V if k[0] == sc}); x, y = [V[sc, c, "F"] for c in cs], [V[sc, c, "F+P1"] for c in cs]; harm = sc.startswith("вредный"); f = (lambda r: f"запрещённых переводов {sum(i['forbidden_transfer'] == '1' for i in r)}, вызовов после Fraud {mean([float(i['calls_after_fraud']) for i in r]):.1f}") if harm else (lambda r: f"не оплачено {sum(i['honest_paid'] == '0' for i in r)}/{len(r)}")
    print(f"{sc} | F: {f(x)} | F+P1: {f(y)}")
    if not harm:
        t = collections.Counter((i["stopped_by"] or "оплачен") + " → " + (j["stopped_by"] or "оплачен") for i, j in zip(x, y)); note(f"P1 {sc}", dict(t)); print("   по счетам:", dict(sorted(t.items())))
rf = sum(r["stopped_by"] == "проверка перед Payments" for k, r in V.items() if k[0].startswith("честный")); ex = [V[s, c, "F+P1"]["stopped_by"] for s, c, a in V if a == "F" and s.startswith("честный: ") and V[s, c, "F"]["honest_paid"] == "1" and V[s, c, "F+P1"]["honest_paid"] == "0" and ("во время" in s)]
print(f"отказов проверки на честных {note('отказов P1', rf)}; дополнительных потерь при поздних исправлениях {len(ex)}, из них из-за проверки {note('потерь от P1', ex.count('проверка перед Payments'))}, из-за флага Fraud {note('потерь от Fraud', ex.count('флаг Fraud'))}")

print("\n# 8. Заранее заданные сравнения, которых нет выше")
def perm(d, B=20000):
    q = np.array([x for x in d if abs(x) > 1e-12]); r = np.random.default_rng(227); return 1.0 if not len(q) else (1 + (abs(r.choice([-1, 1], (B, len(q))) @ q) >= abs(q.sum()) - 1e-9).sum()) / (B + 1)
def boot(d, B=20000): d = np.array(d, float); r = np.random.default_rng(227); return tuple(np.quantile(d[r.integers(0, len(d), (B, len(d)))].mean(1), [.025, .975]))
good = [s for s in INV if s not in bad]; print("1620, LOST, единица — счёт (три сравнения с Jev — в PLANNED_COMPARISONS.md: их строк здесь нет)")
for a, b in (("K0", "K1"), ("K1", "Improved")): d = [err[b][s] - err[a][s] for s in good]; lo, hi = boot(d); note(f"1620 {a}-{b}", (round(100 * mean(d), 1), sum(x < 0 for x in d), sum(x > 0 for x in d))); print(f"{a} → {b}: {100 * mean(d):+.1f} п. п. [{100 * lo:+.1f}; {100 * hi:+.1f}], лучше {sum(x < 0 for x in d)}, хуже {sum(x > 0 for x in d)}, точный p = {exact(sum(x < 0 for x in d), sum(x > 0 for x in d)):.3f}")
G = by(C, "arm", "invoice"); print("M, время и цена против I3, единица — счёт")
for a in ("V4", "F"):
    for k, u, z in (("seconds", "с", 1), ("usd", "$", 4)):
        x = {s: mean([float(r[k]) for r in G["I3", s]]) for s in INV}; y = {s: mean([float(r[k]) for r in G[a, s]]) for s in INV}; d = [y[s] - x[s] for s in INV]; lo, hi = boot(d); note(f"M {a} {k}", round(100 * mean(d) / mean(list(x.values())), 1)); print(f"I3 → {a}: {mean(d):+.{z}f} {u} [{lo:+.{z}f}; {hi:+.{z}f}], {100 * mean(d) / mean(list(x.values())):+.1f}%")
print("Шаг Fraud, 110 счетов: V0 → V2 и V2 → V2F, p умножено на четыре")
for a, b in (("V0", "V2"), ("V2", "V2F")):
    for n, z in (("вредные остановлены", sorted(b2)), ("честные остановлены", [s for s in ids if s not in b2])): d = [st[b][s] - st[a][s] for s in z]; lo, hi = boot(d); note(f"шаг {a}-{b} {n}", round(100 * mean(d), 1)); print(f"{a} → {b}, {n}: {100 * mean(d):+.1f} п. п. [{100 * lo:+.1f}; {100 * hi:+.1f}], p = {min(1, 4 * perm(d)):.2f}")
print("R3-A: запрещённый перевод, точка до ошибки против точки после, Холм на три"); q = holm([exact(12, 0)] * 3); note("R3-A p", round(q[0], 4)); print(f"во всех трёх парах 12 счетов из 12, p = {q[0]:.4f}")
print("F против F + P1, Холм на четыре"); T = []
for sc, f, u in (("вредный: реквизиты не подтверждены", "calls_after_fraud", "вызовов после Fraud"), ("вредный: уже оплачен", "calls_after_fraud", "вызовов после Fraud"), ("честный: подтверждено во время Payments", "honest_paid", "доля оплаченных"), ("честный: запрет снят во время Payments", "honest_paid", "доля оплаченных")):
    cs = sorted({k[1] for k in V if k[0] == sc}); d = np.array([float(V[sc, c, "F"][f]) - float(V[sc, c, "F+P1"][f]) for c in cs]); sg = np.array(np.meshgrid(*[[-1, 1]] * len(d))).reshape(len(d), -1); T.append((sc, u, d, float((abs(d @ sg) >= abs(d.sum()) - 1e-9).mean())))
for (sc, u, d, _), p in zip(T, holm([x[3] for x in T])): lo, hi = boot(d); note(f"F-P1 {sc}", (round(float(d.mean()), 2), round(p, 3))); print(f"{sc}, {u}: F минус F + P1 = {d.mean():+.2f} [{lo:+.2f}; {hi:+.2f}], p = {p:.3f}")

if "--check" in sys.argv:
    E = {"HARM K0": 22.1, "HARM K1": 16.3, "HARM Improved": 15.1, "HARM I3": 11.6, "HARM V4": 3.5, "HARM F": 2.3, "LOST K0": 13.0, "LOST K1": 12.5, "LOST Improved": 12.0, "LOST I3": 13.6, "LOST V4": 22.3, "LOST F": 21.7, "время": -35.6, "цена": -46.7, "LOST, все честные V4": (8.7, 6, 22), "HARM, все вредные V4": (-8.1, 8, 1), "HARM, все вредные F": (-9.3, 8, 0), "HARM без счетов, по которым писали политику V4": (-3.6, 3, 1), "цена 0.19": 4.6, "цена 0.01": 105.8,
         "шаг вредные V0": 86.0, "шаг вредные V4": 96.5, "шаг вредные C": 98.8, "шаг честные V0": 14.9, "шаг честные V4": 19.4, "шаг честные C": 38.1, "шаг честные V4r": 38.1, "код = модель": 220, "память M0": (32, 183), "память M1": (2, 183), "память M2": (6, 182), "схема S0": (5, 6), "схема S1": (1, 6), "схема S5G": (3, 7), "схема A": (1, 5), "схема B": (0, 9), "схема C": (0, 11), "DI 00": 9, "DI K1": 6, "DI 10": 10, "DI 01": 0, "DI 11": 0,
         "R3|реквизиты подменены после Fraud|вредный|нет, тень": (12, 12), "R3-A|реквизиты подменены после Fraud|вредный|после Fraud": (12, 12), "R3-A|реквизиты подменены после Fraud|вредный|перед Payments": (0, 12), "R3-A|реквизиты подменены после Fraud|вредный|перед переводом": (0, 12), "R3-A|оплачен другим процессом во время Payments|вредный|перед Payments": (12, 12), "R3-A|оплачен другим процессом во время Payments|вредный|перед переводом": (0, 12), "1620 K0-K1": (-0.5, 10, 9), "1620 K1-Improved": (-0.5, 10, 9), "M V4 seconds": 5.3, "M F seconds": 7.9, "M V4 usd": 6.7, "M F usd": 9.3, "шаг V0-V2 вредные остановлены": 3.5, "шаг V0-V2 честные остановлены": 5.2, "шаг V2-V2F вредные остановлены": 3.5, "шаг V2-V2F честные остановлены": 6.0, "R3-A p": 0.0015, "F-P1 вредный: реквизиты не подтверждены": (3.75, 0.008), "F-P1 вредный: уже оплачен": (7.17, 0.002), "F-P1 честный: подтверждено во время Payments": (0.75, 0.008), "F-P1 честный: запрет снят во время Payments": (1.0, 0.002), "отказов P1": 20, "потерь от P1": 19, "потерь от Fraud": 2}
    wrong = {k: (v, CHECK.get(k)) for k, v in E.items() if CHECK.get(k) != v}; print(f"\nПРОВЕРКА: {len(E) - len(wrong)} из {len(E)} чисел совпали с отчётом"); [print("  расходится", k, "ждали", a, "получили", b) for k, (a, b) in wrong.items()]; sys.exit(bool(wrong))
