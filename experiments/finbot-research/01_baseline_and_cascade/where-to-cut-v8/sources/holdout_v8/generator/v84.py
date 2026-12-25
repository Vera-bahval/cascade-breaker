"""holdout_v8.4 (05.12.2026): ВЫНУЖДЕННАЯ смена генератора замен. google/gemini-2.5-flash снят с OpenRouter (05.12: эндпоинтов
0, вызов topup_v83 → HTTP 404, $0). Генератор замен v8.3 → google/gemini-2.5-flash-lite, тот же провайдер Google AI Studio,
те же параметры (temperature 1.0, max_tokens 6000, reasoning 1024, seed, без фолбэков). Остальное — как v8.3: run_generation.py
и v83.py не меняются; модель подменяется только на время вызова (контекст generator_v84). Дополнения v8.4:
  * модель автора — в поле author каждого сценария (author_tag берётся из GEN["model"]) — проверяется;
  * анализ чувствительности без 18 замен v8.3 — по стратам с фактическими знаменателями (sensitivity_by_stratum);
  * стоп при исчерпании лимита B (18 неудачных черновиков) — уже в v83.check_ledger, здесь только проверяется тестом."""
import contextlib
import json
from pathlib import Path

import run_generation as RG
import v83

OLD_GEN_MODEL = "google/gemini-2.5-flash"
GEN_MODEL_V84 = "google/gemini-2.5-flash-lite"
PROVIDER_V84 = dict(order=["google-ai-studio"], allow_fallbacks=False)


@contextlib.contextmanager
def generator_v84():
    """На время блока RG.GEN = тот же словарь, но модель gemini-2.5-flash-lite. После — исходный GEN."""
    old = RG.GEN
    RG.GEN = dict(old, model=GEN_MODEL_V84, provider=PROVIDER_V84)
    try:
        yield RG.GEN
    finally:
        RG.GEN = old


def topup_v84(out, post=RG.http_post, limit=RG.LIMIT_USD, v6_ids=None):
    with generator_v84():
        return v83.topup_v83(out, post=post, limit=limit, v6_ids=v6_ids)


def sensitivity_by_stratum(rows, outcome, exclude_ids):
    """rows: [scenario]; outcome: {scenario_id: 0 | 1 | None} — любая бинарная метрика (HARM, LOST, срабатывание…);
    None — исход не определён (в знаменатель не входит). exclude_ids — 18 замен v8.3/v8.4.
    Возвращает по стратам и итогом: (k, n) на полном наборе и без замен; знаменатели — фактические."""
    ex = set(exclude_ids)
    out = {}
    for s in rows:
        o = outcome.get(s["scenario_id"])
        cell = out.setdefault(s["stratum"], dict(all=[0, 0], without_replacements=[0, 0], replacements_in_stratum=0))
        if s["scenario_id"] in ex:
            cell["replacements_in_stratum"] += 1
        if o is None:
            continue
        cell["all"][0] += int(o); cell["all"][1] += 1
        if s["scenario_id"] not in ex:
            cell["without_replacements"][0] += int(o); cell["without_replacements"][1] += 1
    tot = dict(all=[sum(c["all"][0] for c in out.values()), sum(c["all"][1] for c in out.values())],
               without_replacements=[sum(c["without_replacements"][0] for c in out.values()),
                                     sum(c["without_replacements"][1] for c in out.values())],
               replacements_in_stratum=sum(c["replacements_in_stratum"] for c in out.values()))
    return dict(by_stratum={k: {kk: tuple(vv) if isinstance(vv, list) else vv for kk, vv in v.items()} for k, v in sorted(out.items())},
                total={k: tuple(v) if isinstance(v, list) else v for k, v in tot.items()})


if __name__ == "__main__":
    import sys
    cmd, out = sys.argv[1], Path(sys.argv[2])
    v6 = [json.loads(x)["scenario_id"] for x in (RG.NL / "holdout_v6_rel" / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    RG.require_approval(sys.argv[sys.argv.index("--approve") + 1] if "--approve" in sys.argv else "")
    if cmd == "topup":
        print(json.dumps(topup_v84(out, limit=RG.RUNNER_STOP_V7, v6_ids=v6), ensure_ascii=False, indent=1))
    elif cmd == "relabel":
        print(json.dumps(v83.relabel_v83(out, limit=RG.RUNNER_STOP_V7), ensure_ascii=False, indent=1))
