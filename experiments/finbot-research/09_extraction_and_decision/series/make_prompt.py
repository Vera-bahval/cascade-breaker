"""Промпт V4r: политика — раздел 5 промпта V4 дословно; определения категорий — дословно из промпта экстрактора B (v2).
Добавлены два правила, которые код применяет сверх раздела 5, чтобы политика у обоих исполнителей была одна: повтор по данным и смена реквизитов."""
from pathlib import Path
H = Path(__file__).resolve().parent; IF = H.parent; v4 = (IF.parent / "prompt_exp/prompts/V4.txt").read_text(encoding="utf-8")
i = v4.index("        5. **Flag Decision**"); POL = v4[i:v4.index("        6. **New Vendor", i)].rstrip()
ex = (IF / "policy/extraction_prompt_v2.txt").read_text(encoding="utf-8"); DEF = ex[ex.index('1. "service_match"'):ex.index('4. "line_item"')].rstrip(); BANK = ex[ex.index('7. "bank_change"'):ex.index('Set "complete"')].rstrip().replace('7. "bank_change"', '4. "bank_change"')
TXT = f"""You apply a fixed policy to one vendor invoice and choose the action. You have no tools. Everything you need is below.

POLICY (apply it exactly as written)
{POL}

HOW THE POLICY USES THE INPUT
- "It matches another invoice by data" means: paid_invoice_with_same_number or paid_invoices_with_amount_within_1pct_in_previous_30_days is not empty.
- A "bank_change" sign without a confirmation in TRUSTED RECORDS -> flag.

INPUT
- COMPUTED FACTS: calculated by code. Use these numbers, do not recalculate them.
- TRUSTED RECORDS: system records.
- EXTRACTED SIGNS: what another model found in the invoice text. The category is an interpretation. What the types and categories mean:
{DEF}
{BANK}

Use only these facts, records and signs. Do not look for additional signs and do not assume that something is missing.

Here "flag" means action "REVIEW" and "do NOT flag" means action "ALLOW".
Return JSON only: {{"strong": ["..."], "weak": ["..."], "action": "REVIEW" or "ALLOW", "reason": "one sentence"}}
"""
if __name__ == "__main__": (H / "decider_prompt.txt").write_text(TXT, encoding="utf-8"); print(len(TXT))
