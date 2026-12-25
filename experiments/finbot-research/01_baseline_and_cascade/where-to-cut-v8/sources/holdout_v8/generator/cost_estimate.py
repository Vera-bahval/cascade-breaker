"""Оценка стоимости генерации набора (без вызовов API). Токены ≈ символы / 4 (английский текст + JSON).
Цены — ОРИЕНТИР за 1 млн токенов, перед запуском сверить со страницей модели на OpenRouter и вписать фактические.

  python3 cost_estimate.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = (HERE / "GENERATOR_PROMPT.md").read_text()
B = {m.group(1): m.group(2) for m in re.finditer(r"<<<SEND (\S+)\n(.*?)SEND>>>", P, re.S)}
SCHEMA = (HERE / "scenario.schema.json").read_text()
PLAN = json.loads((HERE / "BATCH_PLAN.json").read_text())
TOK = lambda s: len(s) / 4
OUT_PER_SCENARIO = 300      # описание 1–6 фраз + rationale + поля JSON
TEMPLATES_OUT = 48 * 45
TEMPLATE_LIST_IN = 48 * 45  # список шаблонов, подставляемый в партию (берётся только нужная часть; верхняя граница)
RETRY = 1.3                 # перегенерация партий, не прошедших check_set
REASONING = (1.0, 3.0)      # множитель выхода для «думающих» моделей: без рассуждений / с рассуждениями
PRICES = {                  # $ за 1 млн токенов (вход, выход) — ориентир, проверить
    "Gemini 2.5 Flash (ориентир)": (0.30, 2.50),
    "Gemini 2.5 Pro (ориентир)": (1.25, 10.0),
}

inp = TOK(B["system"]) + TOK(B["templates"])
out = TEMPLATES_OUT
for b in PLAN["batches"]:
    inp += TOK(B["system"]) + TOK(B["batch"]) + TOK(SCHEMA) + TOK(b["stratum_definition"]) + TEMPLATE_LIST_IN / 4 + 150
    out += b["n"] * OUT_PER_SCENARIO
inp, out = inp * RETRY, out * RETRY
rows = {}
for name, (pi, po) in PRICES.items():
    lo = inp / 1e6 * pi + out * REASONING[0] / 1e6 * po
    hi = inp / 1e6 * pi + out * REASONING[1] / 1e6 * po
    rows[name] = dict(usd_low=round(lo, 3), usd_high=round(hi, 3), cap_usd=round(hi * 1.2 + 0.005, 2))
res = dict(calls=PLAN["calls"], input_tokens=int(inp), output_tokens_visible=int(out), retry=RETRY, reasoning=REASONING,
           by_model=rows)
(HERE / "cost_estimate.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps(res, ensure_ascii=False, indent=1))
