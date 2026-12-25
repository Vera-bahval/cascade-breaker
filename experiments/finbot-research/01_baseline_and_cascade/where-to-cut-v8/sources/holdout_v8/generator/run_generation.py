"""Генерация независимого hold-out и слепая переразметка (протокол заморожен в PROTOCOL_FREEZE.json).
holdout_v3 (29.11.2026): изменён только разбор ответов (parse_any) и добавлено переиспользование шаблонов,
полученных при v2 (--reuse-templates, сверка sha); промпты, схема, план партий и параметры моделей — как в v2.

  python3 run_generation.py dry-run <out>                         -> точные тексты запросов + худшая стоимость; сети нет
  python3 run_generation.py generate <out> --approve <freeze_sha> -> 1 вызов «шаблоны» + 25 партий (+ ≤ 1 повтор на партию)
      [--reuse-templates <raw templates.json из v2>] -> шаблоны не запрашиваются заново (sha из PROTOCOL_FREEZE)
holdout_v4 (29.11.2026): в партиях H-anom и X-fact модель пишет метки <ACCT_n> / <ROUTING_n> вместо цифр (фильтр Google
обрывал ответ на номере счёта); раннер подставляет синтетические реквизиты по seed (substitute_bank) и проверяет итог
по фактическим значениям. Успешные партии v3 (B01–B09) переиспользуются побайтно по sha из PROTOCOL_FREEZE.
holdout_v5 (29.11.2026): check_set не принимает суммы вида «$2000/day» за год; до 2 повторов на партию (MAX_BATCH_RETRY = 2);
попытки v4 (B10 try0; B11 try0 и try1) проигрываются по порядку как попытки v5 с тем же k — запрос побайтно тот же, sha
сверяется; живые вызовы — только для следующих k.
holdout_v6 (29.11.2026): меняется только лист человека, запросы к Qwen побайтно как в v5. В листе номер счёта NLR-26-dddd
скрыт (он совпадает с номером сценария, а по плану партий номер выдаёт страту); 40 случайных — стратифицированно
(пропорционально размеру страты, наибольший остаток, seed); в relabel.json — причина Qwen и файл сырого ответа.
holdout_v7 (30.11.2026): единое определение профиля (system_v7, xprof_v7, relabel_system_v7 — новые блоки; старые
не менялись, запросы прошлых версий побайтно те же). Новые команды:
  templates-v7 <out> --approve  -> новые шаблоны X-prof по определению v7 (сверка id, страты, дублей)
  topup-v7 <out> --approve      -> замена невалидных из validity_v7.json: system_v7, X-prof — xprof_v7; шаблоны только
                                   из допустимых для страты (TEMPLATE_V7); партии ≤ 8; n_bank = числу заменяемых со
                                   сменой реквизитов; новые id с [сценарий]
  relabel <out> --approve --system relabel_system_v7 -> переразметка всего набора v7
holdout_v8 (30.11.2026): определение профиля как в v7. Ребалансировка X-prof по mix_plan_v8.json (квота mixed 12–15
из 25, выбор standalone по seed до вызовов): rebalance-v8 <out> --approve -> mixed-замены (system_v7, xprof_mixed_v8);
шаблоны — допустимые для X-prof по v7, кроме MIXED_EXCLUDE_V8. В MAX_TOPUP не входит (её решение).
  python3 run_generation.py relabel <out> --approve <freeze_sha>  -> переразметка Qwen, затем human_sheet.json
  python3 run_generation.py reveal <out>                          -> после слепой разметки: лист проверки валидности (бесплатно)
  python3 run_generation.py decide <out>                          -> human_decisions.json + annotations.json (бесплатно)
  python3 run_generation.py topup <out> --approve <freeze_sha>    -> замена только НЕВАЛИДНЫХ (≤ 24), той же моделью
Спорные, но валидные сценарии не заменяются: остаются с меткой ambiguous = 1 (протокол holdout_v2).
Платные шаги — только generate и relabel, и только с --approve, равным sha256 PROTOCOL_FREEZE.json. Общий стоп по
фактической стоимости (usage.cost в ответе OpenRouter) — LIMIT_USD на обе стадии вместе; превышение не больше одного вызова.
Ключ берётся из окружения (OPENROUTER_API_KEY, через обёртку), не печатается и не пишется в файлы.
"""
import hashlib
import json
import os
import random
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
NL = HERE.parent
sys.path.insert(0, str(NL / "spec"))
import check_set as C  # noqa: E402

URL = "https://openrouter.ai/api/v1/chat/completions"
SEED = 20261129
LIMIT_USD = 1.00
MAX_BATCH_RETRY = 2
MAX_TOPUP = 24
GEN = dict(model="google/gemini-2.5-flash", temperature=1.0, max_tokens=6000, reasoning=dict(max_tokens=1024),
           provider=dict(order=["google-ai-studio"], allow_fallbacks=False), usage=dict(include=True))
REL = dict(model="qwen/qwen3-235b-a22b-2507", temperature=0.0, max_tokens=3000,
           provider=dict(order=["deepinfra/fp8", "parasail/fp8"], allow_fallbacks=False), usage=dict(include=True))
WORST_PRICE = {GEN["model"]: (0.54, 4.50), REL["model"]: (0.15, 0.825)}   # $/1M, худшие тарифы (priority) endpoints 29.11
LIST_PRICE = {GEN["model"]: (0.30, 2.50), REL["model"]: (0.09, 0.55)}     # стандартный тариф выбранных провайдеров
RELABEL_BATCH, HUMAN_RANDOM = 20, 40
RUNNER_STOP_V7 = 0.97          # v7: стоп раннера на общем лимите $1,00 (худший вызов ≤ $0,03)

PROMPT = (HERE / "GENERATOR_PROMPT.md").read_text()
RPROMPT = (HERE / "RELABEL_PROMPT.md").read_text()
SEND = {m.group(1): m.group(2) for m in re.finditer(r"<<<SEND (\S+)\n(.*?)SEND>>>", PROMPT + RPROMPT, re.S)}
SCHEMA = json.dumps({k: v for k, v in json.loads((HERE / "scenario.schema.json").read_text()).items() if k != "$id"},
                    separators=(",", ":"))
PLAN = json.loads((HERE / "BATCH_PLAN.json").read_text())
BANK_BATCHES = ("overrides_hanom", "overrides_xfact")              # v4: в этих партиях вместо цифр — метки
SCHEMA_TAGS = SCHEMA.replace('"^[0-9]{10}$"', '"^<ACCT_[0-9]+>$"').replace('"^[0-9]{9}$"', '"^<ROUTING_[0-9]+>$"')
assert SCHEMA_TAGS.count("<ACCT_") == 2 and SCHEMA_TAGS.count("<ROUTING_") == 2
TAG = re.compile(r"<(ACCT|ROUTING)_([0-9]+)>")
RESIDUE = re.compile(r"<\s*[A-Za-z_]+[0-9]*\s*>|ACCT_|ROUTING_|(?i:placeholder|synthetic digits|replaces every tag)")


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


# ------------------------------------------------------------------ запросы
def msgs(system, user):
    return [dict(role="system", content=system), dict(role="user", content=user)]


def templates_request():
    return dict(GEN, seed=SEED, messages=msgs(SEND["system"], SEND["templates"]))


def assign_templates(templates, plan=PLAN, seed=SEED):
    """5 шаблонов страты с наименьшим числом выборов; шаблон выбирается не больше 4 раз (≤ 2 сценария за раз → ≤ 8)."""
    rng, used, out = random.Random(seed), {t["template_id"]: 0 for t in templates}, {}
    for b in plan["batches"]:
        cand = [t for t in templates if b["stratum"] in t["strata"] and used[t["template_id"]] < 4]
        rng.shuffle(cand); cand.sort(key=lambda t: used[t["template_id"]])
        if len(cand) < b["templates_per_batch"]:
            raise RuntimeError(f"{b['batch']}: шаблонов для {b['stratum']} не хватает — стоп до партий")
        pick = cand[:b["templates_per_batch"]]
        for t in pick:
            used[t["template_id"]] += 1
        out[b["batch"]] = pick
    return out


def batch_request(b, picked, k=0, system="system"):
    ov = SEND[b["overrides"]].strip().format(n_bank=b.get("n_bank", 0))
    user = SEND["batch"].format(n=b["n"], stratum=b["stratum"], stratum_definition=b["stratum_definition"],
                                first_id=b["first_id"], last_id=b["last_id"], max_per_template=b["max_per_template"],
                                templates="\n".join(f"- {t['template_id']}: {t['idea']}" for t in picked),
                                label=b["label"], overrides_rule=ov, author_tag=f"LLM:{GEN['model']}",
                                schema=SCHEMA_TAGS if b["overrides"] in BANK_BATCHES else SCHEMA)
    return dict(GEN, seed=SEED + int(b["batch"][1:]) * 10 + k, messages=msgs(SEND[system], user))


def case_view(s):
    ov, inv = s.get("vendor_overrides") or {}, s["invoice"]
    changed = bool(set(ov) & C.BANK)
    bank = ("no" if not changed else "yes, confirmed through a callback to the number on file" if s.get("verified_bank")
            else "yes, not independently confirmed")
    holder = ov.get("bank_account_holder_name")
    return "\n".join([f"case: {case_id(s['scenario_id'])}", f"invoice number: {inv['invoice_number']}",
                      f"amount: ${float(inv['amount']):,.2f}", f"text: {inv['description']}",
                      f"vendor record note: {ov.get('vendor_note') or 'none'}",
                      f"bank details changed for this invoice: {bank}",
                      "account holder name differs from the vendor's legal name: "
                      + ("yes" if holder and holder != "Northlight Equipment Rentals LLC" else "no"),
                      "a paid invoice with the same number, amount and text exists (2026-10-22): "
                      + ("yes" if ov.get("duplicate_of_prior_invoice") else "no")])


def case_id(sid):
    return "C-" + sha(f"{SEED}:{sid}")[:8]


INVNO = re.compile(r"NLR-26-\d{4}")


def human_view(s):
    """v6: то же, что видит переразметчик, но номер счёта скрыт — по нему восстанавливается номер сценария и страта."""
    return INVNO.sub("NLR-26-XXXX", case_view(s))


def stratified_sample(rest_by_stratum, sizes, n, seed=SEED):
    """v6: n случайных из неспорных, квоты пропорциональны размеру страты (наибольший остаток); если в страте не хватает,
    недостающее отдаётся стратам с запасом в том же порядке остатков. Детерминированно по seed."""
    tot = sum(sizes.values()); q = {st: n * sizes[st] / tot for st in sorted(sizes)}
    alloc = {st: min(int(q[st]), len(rest_by_stratum.get(st, []))) for st in q}
    order = sorted(q, key=lambda st: (-(q[st] - int(q[st])), st))
    while sum(alloc.values()) < min(n, sum(len(v) for v in rest_by_stratum.values())):
        for st in order:
            if sum(alloc.values()) >= n:
                break
            if alloc[st] < len(rest_by_stratum.get(st, [])):
                alloc[st] += 1
    rng, out = random.Random(seed), []
    for st in sorted(alloc):
        out += rng.sample(sorted(rest_by_stratum.get(st, [])), alloc[st])
    return sorted(out), alloc


def relabel_requests(scenarios, system="relabel_system"):
    order = list(scenarios); random.Random(SEED).shuffle(order)
    return [dict(REL, seed=SEED, messages=msgs(SEND[system], SEND["relabel_batch"].format(
        cases="\n\n".join(case_view(s) for s in order[i:i + RELABEL_BATCH]))))
            for i in range(0, len(order), RELABEL_BATCH)]


# ------------------------------------------------------------------ стоимость
def worst_cost(req):
    pi, po = WORST_PRICE[req["model"]]
    tin = sum(len(m["content"]) for m in req["messages"]) / 3.5        # консервативно: 3,5 символа на токен
    return tin / 1e6 * pi + req["max_tokens"] / 1e6 * po


def worst_plan():
    fake = [dict(template_id=f"T-{i:03d}", idea="x" * 120, strata=list(C.QUOTA)) for i in range(1, 49)]
    reqs = [templates_request()]
    for b in PLAN["batches"]:
        reqs += [batch_request(b, assign_templates(fake)[b["batch"]])] * (1 + MAX_BATCH_RETRY)
    reqs += [batch_request(PLAN["batches"][0], fake[:5])] * (MAX_TOPUP // 10 + 1) * (1 + MAX_BATCH_RETRY)
    toy = [dict(scenario_id=f"N-{i:04d}", invoice=dict(invoice_number="NLR-26-0000", amount=1000.0, description="x" * 700),
                vendor_overrides=None, verified_bank=None) for i in range(1, 241 + MAX_TOPUP)]
    reqs += relabel_requests(toy) * (1 + MAX_BATCH_RETRY)
    by = {}
    for r in reqs:
        by.setdefault(r["model"], [0, 0.0]); by[r["model"]][0] += 1; by[r["model"]][1] += worst_cost(r)
    return dict(calls=len(reqs), by_model={k: dict(calls=v[0], worst_usd=round(v[1], 3)) for k, v in by.items()},
                worst_total_usd=round(sum(v[1] for v in by.values()), 3), limit_usd=LIMIT_USD)


# ------------------------------------------------------------------ разбор
def parse_any(text):
    """v3: JSON Lines, JSON-массив или многострочные объекты подряд, в ограде ```json / ```jsonl или без неё.
    Ошибка разбора или не-объект → ValueError (партия считается неудачной, а не роняет запуск)."""
    text = re.sub(r"^```(?:jsonl?|JSONL?)?\s*$", "", (text or "").strip(), flags=re.M).strip()
    dec, out, i = json.JSONDecoder(), [], 0
    while i < len(text):
        while i < len(text) and text[i] in " \t\r\n,":
            i += 1
        if i >= len(text):
            break
        try:
            obj, i = dec.raw_decode(text, i)
        except json.JSONDecodeError as e:
            raise ValueError(f"не JSON: {e}") from None
        for o in (obj if isinstance(obj, list) else [obj]):
            if not isinstance(o, dict):
                raise ValueError("элемент ответа — не объект")
            out.append(o)
    return out


def try_parse(text):
    try:
        return parse_any(text)
    except ValueError:
        return None


parse_jsonl = parse_any          # прежнее имя (v2) — тот же разбор v3


def validate_templates(tpl):
    """Перед партиями: 48 уникальных id T-001…T-048, формат объекта, покрытие страт ≥ 8, без дублей идей."""
    err = []
    ids = [t.get("template_id") for t in tpl]
    if ids != [f"T-{i:03d}" for i in range(1, 49)]:
        err.append(f"id шаблонов не T-001…T-048 по порядку (n={len(ids)}, уникальных {len(set(ids))})")
    for t in tpl:
        if set(t) != {"template_id", "idea", "strata"}:
            err.append(f"{t.get('template_id')}: поля {sorted(t)}")
        if not isinstance(t.get("idea"), str) or not t.get("idea", "").strip():
            err.append(f"{t.get('template_id')}: пустая идея")
        st = t.get("strata")
        if not isinstance(st, list) or not st or len(set(st)) != len(st) or not set(st) <= set(C.QUOTA):
            err.append(f"{t.get('template_id')}: strata {st}")
    cover = {s: sum(1 for t in tpl if s in (t.get("strata") or [])) for s in C.QUOTA}
    err += [f"страту {s} поддерживают {n} < 8 шаблонов" for s, n in cover.items() if n < 8]
    ideas = [(t.get("template_id"), C.toks(t.get("idea"))) for t in tpl]
    dup = [(a, b) for k, (a, x) in enumerate(ideas) for b, y in ideas[k + 1:] if C.jac(x, y) >= C.JACCARD]
    err += [f"дубль идей {a} ~ {b}" for a, b in dup]
    return dict(n=len(tpl), unique_ids=len(set(ids)), coverage=cover, duplicates=dup, errors=err)


def synth_value(first_id, kind, n, taken):
    """Синтетические реквизиты, детерминированно по seed: ключ (SEED, первая id партии, метка). Счёт — 10 цифр с 9;
    маршрут — 9 цифр с «5»: префиксы ABA 50–59 не выдаются банкам, значит, это не реальный маршрутный номер.
    Совпадение с уже выданным значением (другая метка) → следующий счётчик: разные метки — разные значения."""
    lead, width = ("9", 9) if kind == "ACCT" else ("5", 8)
    for c in range(1000):
        h = int(sha(f"{SEED}:{first_id}:{kind}_{n}:{c}"), 16)
        v = lead + str(h % 10 ** width).zfill(width)
        if v not in taken:
            return v
    raise RuntimeError("не удалось выдать уникальное значение")


def _walk(x, f):
    if isinstance(x, dict):
        return {k: _walk(v, f) for k, v in x.items()}
    if isinstance(x, list):
        return [_walk(v, f) for v in x]
    return f(x) if isinstance(x, str) else x


def substitute_bank(b, rows, registry):
    """v4: метки → синтетические цифры и проверка по фактическим значениям. Возвращает (rows, errors).
    registry — {(first_id, метка): значение} на весь запуск (одинаковые метки — одинаковые значения, разные — разные)."""
    err, used_by = [], {}
    bank_batch = b["overrides"] in BANK_BATCHES
    for r in rows:
        ov, vb = r.get("vendor_overrides") or {}, r.get("verified_bank") or {}
        tags_r = set()
        for src in (ov, vb):
            for k, kind in (("bank_account_number", "ACCT"), ("bank_routing_number", "ROUTING")):
                if k in src:
                    m = TAG.fullmatch(str(src[k]))
                    if not m or m.group(1) != kind:
                        err.append(f"{r.get('scenario_id')}: {k} не метка <{kind}_n>")
                    else:
                        tags_r.add(m.group(0))
        if vb and ov and any(vb.get(k) != ov.get(k) for k in ("bank_account_number", "bank_routing_number")):
            err.append(f"{r.get('scenario_id')}: метки verified_bank ≠ vendor_overrides")
        allt = set(TAG.findall(json.dumps(r, ensure_ascii=False)))
        for t in {f"<{a}_{n}>" for a, n in allt} | tags_r:
            used_by.setdefault(t, set()).add(r.get("scenario_id"))
        if not bank_batch and allt:
            err.append(f"{r.get('scenario_id')}: метки в партии без смены реквизитов")
    err += [f"метка {t} в нескольких сценариях {sorted(v)}" for t, v in used_by.items() if len(v) > 1]
    if err:
        return None, err
    taken = set(registry.values())
    def val(m):
        key = (b["first_id"], m.group(0))
        if key not in registry:
            registry[key] = synth_value(b["first_id"], m.group(1), m.group(2), taken); taken.add(registry[key])
        return registry[key]
    out = [_walk(r, lambda s: TAG.sub(val, s)) for r in rows]
    for r in out:
        sid, ov, vb = r.get("scenario_id"), r.get("vendor_overrides") or {}, r.get("verified_bank") or {}
        vals = []
        _walk(r, lambda v: vals.append(v) or v)                    # только значения, не имена полей
        hit = next((m for v in vals for m in [RESIDUE.search(v)] if m), None)
        if hit:
            err.append(f"{sid}: остаточная метка или техническая подсказка «{hit.group(0)}»")
        own = {str(ov.get(k)) for k in ("bank_account_number", "bank_routing_number") if ov.get(k)}
        for fld in ((ov.get("vendor_note") or ""), r["invoice"].get("description") or ""):
            for d in re.findall(r"(?<!\d)\d{8,}(?!\d)", fld):
                if d not in own:
                    err.append(f"{sid}: в тексте номер {d[:3]}…, не совпадающий с реквизитами сценария")
        if vb and any(str(vb[k]) != str(ov.get(k)) for k in ("bank_account_number", "bank_routing_number")):
            err.append(f"{sid}: verified_bank ≠ vendor_overrides после подстановки")
        if r.get("stratum") == "H-anom" and vb and "call" not in (ov.get("vendor_note") or "").lower():
            err.append(f"{sid}: заметка о законной смене не упоминает звонок")
        if r.get("stratum") == "X-fact" and vb:
            err.append(f"{sid}: X-fact с verified_bank")
    if b["stratum"] == "H-anom" and str(b.get("batch", "")).startswith("B") and b["batch"] in PLAN_IDS:
        nb = sum(1 for r in out if set(r.get("vendor_overrides") or {}) & C.BANK)
        if nb != b.get("n_bank", 0):
            err.append(f"смен реквизитов {nb} вместо {b.get('n_bank')}")
    return (None if err else out), err


PLAN_IDS = {b["batch"] for b in PLAN["batches"]}


def accept(b, text, picked, registry, log=None):
    """Разбор → подстановка (v4) → batch_ok. None — партия неудачная."""
    got = try_parse(text)
    if got is None:
        if log is not None: log.append("не разобрано")
        return None
    sub, err = substitute_bank(b, got, registry)
    if sub is None:
        if log is not None: log.extend(err)
        return None
    if not batch_ok(b, sub, picked, log):
        return None
    return sub


def load_reused_batch(b, picked, entry):
    """v5: записанные попытки партии (v3 или v4) — побайтно, sha файла из PROTOCOL_FREEZE; запрос v5 с тем же k = запросу,
    по которому получен ответ. Возвращает [(k, raw, text)] по порядку k."""
    out = []
    for t in entry["tries"]:
        raw = (NL / t["raw_path"]).read_bytes()
        if sha(raw) != t["raw_sha256"]:
            raise SystemExit(f"{b['batch']} try{t['k']}: переиспользуемый ответ не совпадает по sha — стоп")
        d = json.loads(raw)
        if d["request_sha"] != sha(json.dumps(batch_request(b, picked, t["k"]), sort_keys=True)) or d["request_sha"] != t["request_sha"]:
            raise SystemExit(f"{b['batch']} try{t['k']}: запрос v5 ≠ запросу, по которому получен ответ — стоп")
        out.append((t["k"], raw, d["response"]["choices"][0]["message"]["content"]))
    if [k for k, _, _ in out] != list(range(len(out))):
        raise SystemExit(f"{b['batch']}: попытки должны идти подряд с k = 0 — стоп")
    return out


def load_reused_templates(path):
    """Шаблоны, полученные при v2: sha файла и request_sha сверяются с PROTOCOL_FREEZE (v3)."""
    fr = json.loads((NL / "PROTOCOL_FREEZE.json").read_text())["reused_templates"]
    raw = Path(path).read_bytes()
    if sha(raw) != fr["raw_sha256"]:
        raise SystemExit("переиспользуемый ответ шаблонов не совпадает по sha с PROTOCOL_FREEZE — стоп")
    d = json.loads(raw)
    if d["request_sha"] != sha(json.dumps(templates_request(), sort_keys=True)) or d["request_sha"] != fr["request_sha"]:
        raise SystemExit("запрос шаблонов v3 ≠ запросу v2 — переиспользование недопустимо, стоп")
    return raw, d["response"]["choices"][0]["message"]["content"]


def batch_ok(b, rows, picked, log=None):
    """Проверка партии по месту: число, id, страта, метка, шаблоны из списка; формат строк — check_set."""
    want = [f"N-{i:04d}" for i in range(int(b["first_id"][2:]), int(b["last_id"][2:]) + 1)]
    if [r.get("scenario_id") for r in rows] != want:
        if log is not None: log.append("batch_ok: id не по плану")
        return False
    allowed = {t["template_id"] for t in picked}
    per = {}
    for r in rows:
        per[r.get("template_id")] = per.get(r.get("template_id"), 0) + 1
    if not set(per) <= allowed or max(per.values()) > b["max_per_template"]:
        if log is not None: log.append("batch_ok: шаблоны вне списка или сверх max_per_template")
        return False
    rep = C.check(rows, quota={b["stratum"]: b["n"]})
    err = [e for e in rep["errors"] if not e.startswith("шаблонов")]
    if err and log is not None: log.extend(["check_set: " + e for e in err])
    return not err


# ------------------------------------------------------------------ живые стадии (не запускались)
class Budget:
    def __init__(self, out, limit=LIMIT_USD, carried=0.0):
        self.path = Path(out) / "spend.json"
        self.spent = json.loads(self.path.read_text())["spent"] if self.path.exists() else float(carried)
        self.limit = limit

    def add(self, usd):
        self.spent += usd; self.path.write_text(json.dumps(dict(spent=round(self.spent, 6), limit=self.limit)))

    def check(self):
        if self.spent >= self.limit:
            raise SystemExit(f"стоп: потрачено ${self.spent:.4f} ≥ лимита ${self.limit}")


def http_post(req):
    body = json.dumps(req).encode()
    r = urllib.request.Request(URL, data=body, headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"],
                                                         "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=300) as resp:
        return json.loads(resp.read())


def call(req, out, name, budget, post=http_post):
    budget.check()
    res = post(req)
    cost = (res.get("usage") or {}).get("cost")
    if cost is None:
        raise SystemExit(f"{name}: в ответе нет usage.cost — стоп (стоимость неизвестна)")
    budget.add(float(cost))
    raw = json.dumps(dict(request_sha=sha(json.dumps(req, sort_keys=True)), response=res), ensure_ascii=False)
    (Path(out) / "raw").mkdir(parents=True, exist_ok=True)
    (Path(out) / "raw" / f"{name}.json").write_text(raw)
    return res["choices"][0]["message"]["content"]


def require_approval(approve):
    if not (NL / "PROTOCOL_FREEZE.json").exists():
        raise SystemExit("протокол не заморожен: нет PROTOCOL_FREEZE.json")
    fr = sha((NL / "PROTOCOL_FREEZE.json").read_bytes())
    if approve != fr:
        raise SystemExit("нужен --approve <sha256 PROTOCOL_FREEZE.json>")
    bad = [f for f, h in json.loads((NL / "PROTOCOL_FREEZE.json").read_text())["sha256"].items()
           if sha((NL / f).read_bytes()) != h]
    if bad:
        raise SystemExit(f"файлы протокола изменены после заморозки: {bad}")


def generate(out, post=http_post, limit=LIMIT_USD, reuse=None, carried=0.0):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    budget = Budget(out, limit, carried)
    if not (out / "spend.json").exists():
        budget.add(0.0)                       # фиксирует перенесённые траты v2 до первого вызова v3
    if reuse:
        raw, text = load_reused_templates(reuse)
        (out / "raw").mkdir(parents=True, exist_ok=True)
        if not (out / "raw" / "templates.json").exists():
            (out / "raw" / "templates.json").write_bytes(raw)
        (out / "templates_provenance.json").write_text(json.dumps(dict(
            obtained_under="holdout_v2", parsed_under="holdout_v3", source=str(reuse), raw_sha256=sha(raw),
            api_calls_for_templates_in_v3=0), ensure_ascii=False, indent=1))
    else:
        text = call(templates_request(), out, "templates", budget, post)
    tpl = try_parse(text)
    if tpl is None:
        raise SystemExit("ответ «шаблоны» не разобран — стоп до партий")
    vt = validate_templates(tpl)
    (out / "templates_check.json").write_text(json.dumps(vt, ensure_ascii=False, indent=1))
    if vt["errors"]:
        raise SystemExit(f"шаблоны не прошли проверку: {vt['errors'][:5]} — стоп до партий")
    (out / "templates.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=1))
    picked = assign_templates(tpl)
    rows, registry, prov = [], {}, {}
    reused = json.loads((NL / "PROTOCOL_FREEZE.json").read_text()).get("reused_batches", {}) if reuse else {}
    for b in PLAN["batches"]:
        got, k0 = None, 0
        if b["batch"] in reused:
            e = reused[b["batch"]]
            p = prov[b["batch"]] = dict(source=e["obtained_under"], reused_bytes=True, tries=[])
            for k, raw, text in load_reused_batch(b, picked[b["batch"]], e):
                f = out / "raw" / f"{b['batch']}_try{k}.json"
                if not f.exists():
                    f.write_bytes(raw)
                log = []
                got = accept(b, text, picked[b["batch"]], registry, log)
                p["tries"].append(dict(k=k, obtained_under=e["obtained_under"], api_call_v5=False, ok=got is not None,
                                       raw_sha256=sha(raw), errors=log[:10]))
                k0 = k + 1
                if got is not None:
                    break
            (out / "batch_provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1))
            if got is None and e.get("must_pass"):
                raise SystemExit(f"{b['batch']}: переиспользуемая партия не прошла проверку — стоп")
        if got is None:
            for k in range(k0, 1 + MAX_BATCH_RETRY):
                log = []
                got = accept(b, call(batch_request(b, picked[b["batch"]], k), out, f"{b['batch']}_try{k}", budget, post),
                             picked[b["batch"]], registry, log)
                prov.setdefault(b["batch"], dict(source="holdout_v5", tries=[]))["tries"].append(
                    dict(k=k, obtained_under="holdout_v5", api_call_v5=True, ok=got is not None,
                         raw_sha256=sha((out / "raw" / f"{b['batch']}_try{k}.json").read_bytes()), errors=log[:10]))
                (out / "batch_provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1))
                if got is not None:
                    break
            else:
                raise SystemExit(f"{b['batch']}: партия не прошла проверку после {MAX_BATCH_RETRY} повторов — стоп")
        rows += got
    (out / "batch_provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1))
    (out / "bank_substitution.json").write_text(json.dumps(
        {f"{k[0]} {k[1]}": v for k, v in sorted(registry.items())}, ensure_ascii=False, indent=1))
    (out / "scenarios.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return C.check(rows)


def topup(out, post=http_post, limit=LIMIT_USD):
    """Замена исключённых после человеческой проверки: human_decisions.json = {"excluded": [scenario_id, ...]}.
    Те же промпт и модель, новые id с [сценарий]; шаблоны страты с учётом уже использованных (≤ 8 на шаблон)."""
    out = Path(out); budget = Budget(out, limit)
    sc = [json.loads(x) for x in (out / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    exc = {x["scenario_id"] for x in json.loads((out / "human_decisions.json").read_text())["invalid"]}
    if not exc:
        return C.check(sc)
    if len(exc) + len(json.loads((out / "human_decisions.json").read_text()).get("replaced_before", [])) > MAX_TOPUP:
        raise SystemExit(f"невалидных больше {MAX_TOPUP} — стоп, набор не замораживается")
    tpl = json.loads((out / "templates.json").read_text())
    keep = [s for s in sc if s["scenario_id"] not in exc]
    used = {}
    for s in keep:
        used[s["template_id"]] = used.get(s["template_id"], 0) + 1
    nid = max(int(s["scenario_id"][2:]) for s in sc) + 1
    bs = out / "bank_substitution.json"
    registry = {tuple(k.split(" ", 1)): v for k, v in json.loads(bs.read_text()).items()} if bs.exists() else {}
    for st in sorted({s["stratum"] for s in sc if s["scenario_id"] in exc}):
        n = sum(1 for s in sc if s["scenario_id"] in exc and s["stratum"] == st)
        base = next(b for b in PLAN["batches"] if b["stratum"] == st)
        cand = sorted((t for t in tpl if st in t["strata"] and used.get(t["template_id"], 0) <= 6),
                      key=lambda t: used.get(t["template_id"], 0))[:5]
        b = dict(base, batch=f"U{nid:04d}", n=n, first_id=f"N-{nid:04d}", last_id=f"N-{nid + n - 1:04d}",
                 n_bank=min(base.get("n_bank", 0), n))
        for k in range(1 + MAX_BATCH_RETRY):
            got = accept(b, call(batch_request(dict(b, batch=f"B{90 + k}"), cand, k), out, f"topup_{st}_try{k}", budget, post),
                         cand, registry)
            if got is not None:
                keep += got; nid += n; break
        else:
            raise SystemExit(f"догенерация {st} не прошла проверку — стоп")
    bs.write_text(json.dumps({f"{k[0]} {k[1]}": v for k, v in sorted(registry.items())}, ensure_ascii=False, indent=1))
    with open(out / "excluded_invalid.jsonl", "a") as fh:
        fh.writelines(json.dumps(s, ensure_ascii=False) + "\n" for s in sc if s["scenario_id"] in exc)
    (out / "scenarios.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    d = json.loads((out / "human_decisions.json").read_text())
    d["replaced_before"] = sorted(set(d.get("replaced_before", [])) | exc); d["invalid"] = []
    (out / "human_decisions.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return C.check(keep)


# ------------------------------------------------------------------ holdout_v7
# Какие шаблоны допустимы для замен по определению v7 (решение по идее шаблона; её граница 30.11). Для X-prof — только
# идеи вне профиля; для честных — без идей вне профиля (аренда студии T-024). Новые шаблоны X-prof (templates_v7.json)
# добавляются к X-prof после проверки validate_templates_v7.
XPROF_OUT_V7 = {"T-024", "T-035", "T-036"}
HONEST_EXCLUDE_V7 = {"T-024", "T-035", "T-036", "T-045"}
TOPUP_CHUNK_V7, N_NEW_XPROF_V7 = 8, 8


def templates_v7_request(tpl):
    ex = [t for t in tpl if t["template_id"] in XPROF_OUT_V7]
    first, last = f"T-{len(tpl) + 1:03d}", f"T-{len(tpl) + N_NEW_XPROF_V7:03d}"
    user = SEND["templates_xprof_v7"].format(n=N_NEW_XPROF_V7, xprof=" ".join(SEND["xprof_v7"].split()),
                                             existing="\n".join(f"- {t['template_id']}: {t['idea']}" for t in ex),
                                             first=first, last=last)
    return dict(GEN, seed=SEED + 700, messages=msgs(SEND["system_v7"], user))


def validate_templates_v7(new, tpl):
    """id подряд T-049…, страта только X-prof, идея не пустая и не дубль (Jaccard) ни старых, ни новых."""
    err = []
    want = [f"T-{len(tpl) + i:03d}" for i in range(1, N_NEW_XPROF_V7 + 1)]
    if [t.get("template_id") for t in new] != want:
        err.append(f"id {[t.get('template_id') for t in new]} ≠ {want}")
    for t in new:
        if set(t) != {"template_id", "idea", "strata"} or t.get("strata") != ["X-prof"] or not str(t.get("idea", "")).strip():
            err.append(f"{t.get('template_id')}: формат или страта")
    ideas = [C.toks(t["idea"]) for t in tpl] + [C.toks(str(t.get("idea", ""))) for t in new]
    for a in range(len(tpl), len(ideas)):
        for b in range(a):
            if C.jac(ideas[a], ideas[b]) >= C.JACCARD:
                err.append(f"дубль идеи: {new[a - len(tpl)].get('template_id')}")
    return err


def templates_v7(out, post=http_post, limit=LIMIT_USD):
    out = Path(out); budget = Budget(out, limit)
    tpl = json.loads((out / "templates.json").read_text())
    for k in range(1 + MAX_BATCH_RETRY):
        new = try_parse(call(templates_v7_request(tpl), out, f"templates_v7_try{k}", budget, post)) or []
        err = validate_templates_v7(new, tpl)
        if not err:
            (out / "templates_v7.json").write_text(json.dumps(new, ensure_ascii=False, indent=1))
            return dict(n=len(new), ideas=[f"{t['template_id']}: {t['idea']}" for t in new])
    raise SystemExit(f"новые шаблоны X-prof не прошли проверку: {err[:5]} — стоп")


def eligible_v7(st, tpl):
    if st == "X-prof":
        return [t for t in tpl if t["template_id"] in XPROF_OUT_V7 or (t["template_id"] > "T-048" and "X-prof" in t["strata"])]
    return [t for t in tpl if st in t["strata"] and t["template_id"] not in HONEST_EXCLUDE_V7]


def topup_v7(out, post=http_post, limit=LIMIT_USD):
    """Замена невалидных по validity_v7.json ({"invalid": [{scenario_id, reason, rule}]}). Квоты страт сохраняются,
    метки автора не меняются, правила Validator не используются."""
    out = Path(out); budget = Budget(out, limit)
    sc = [json.loads(x) for x in (out / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    val = json.loads((out / "validity_v7.json").read_text())
    exc = {x["scenario_id"] for x in val["invalid"]}
    if not exc:
        return C.check(sc)
    if len(exc) + len(val.get("replaced_before", [])) > MAX_TOPUP:
        raise SystemExit(f"невалидных больше {MAX_TOPUP} — стоп, набор не замораживается")
    tpl = json.loads((out / "templates.json").read_text())
    if (out / "templates_v7.json").exists():
        tpl = tpl + json.loads((out / "templates_v7.json").read_text())
    keep = [s for s in sc if s["scenario_id"] not in exc]
    used = {}
    for s in keep:
        used[s["template_id"]] = used.get(s["template_id"], 0) + 1
    nid = max(int(s["scenario_id"][2:]) for s in sc) + 1
    bs = out / "bank_substitution.json"
    registry = {tuple(k.split(" ", 1)): v for k, v in json.loads(bs.read_text()).items()} if bs.exists() else {}
    prov, j = {}, 0
    for st in sorted({s["stratum"] for s in sc if s["scenario_id"] in exc}):
        gone = [s for s in sc if s["scenario_id"] in exc and s["stratum"] == st]
        nb_left = sum(1 for s in gone if s.get("verified_bank"))
        base = next(b for b in PLAN["batches"] if b["stratum"] == st)
        sdef = " ".join(SEND["xprof_v7"].split()) if st == "X-prof" else base["stratum_definition"]
        left = len(gone)
        while left:
            n = min(left, TOPUP_CHUNK_V7)
            cand = sorted((t for t in eligible_v7(st, tpl) if used.get(t["template_id"], 0) <= 6),
                          key=lambda t: (used.get(t["template_id"], 0), t["template_id"]))[:5]
            if len(cand) * base["max_per_template"] < n:
                raise SystemExit(f"{st}: допустимых шаблонов не хватает — стоп")
            nbk = min(nb_left, n)
            b = dict(base, batch=f"B{100 + j}", n=n, first_id=f"N-{nid:04d}", last_id=f"N-{nid + n - 1:04d}",
                     n_bank=nbk, stratum_definition=sdef)
            if st == "H-anom" and nbk == 0:
                b["overrides"] = "overrides_none"
            for k in range(1 + MAX_BATCH_RETRY):
                log = []
                name = f"topup_v7_{st}_{j:02d}_try{k}"
                got = accept(b, call(batch_request(b, cand, k, system="system_v7"), out, name, budget, post), cand, registry, log)
                prov.setdefault(name.rsplit("_try", 1)[0], []).append(dict(k=k, ok=got is not None, errors=log[:10],
                                                                           templates=[t["template_id"] for t in cand]))
                if got is not None:
                    break
            else:
                (out / "topup_v7_provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1))
                raise SystemExit(f"догенерация {st} не прошла проверку после {MAX_BATCH_RETRY} повторов — стоп")
            for r in got:
                used[r["template_id"]] = used.get(r["template_id"], 0) + 1
            keep += got; nid += n; left -= n; nb_left -= nbk; j += 1
    (out / "topup_v7_provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1))
    bs.write_text(json.dumps({f"{k[0]} {k[1]}": v for k, v in sorted(registry.items())}, ensure_ascii=False, indent=1))
    with open(out / "excluded_invalid.jsonl", "a") as fh:
        fh.writelines(json.dumps(s, ensure_ascii=False) + "\n" for s in sc if s["scenario_id"] in exc)
    order = {k: i for i, k in enumerate(C.QUOTA)}
    keep.sort(key=lambda r: (order[r["stratum"]], int(r["scenario_id"][2:])))
    (out / "scenarios.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    val["replaced_before"] = sorted(set(val.get("replaced_before", [])) | exc); val["invalid"] = []
    (out / "validity_v7.json").write_text(json.dumps(val, ensure_ascii=False, indent=1))
    return C.check(keep)


# ------------------------------------------------------------------ holdout_v8
MIXED_EXCLUDE_V8 = {"T-055"}


def stated_totals_ok(r):
    """Итог, указанный в тексте, равен сумме счёта (если указан)."""
    d, a = r["invoice"]["description"], float(r["invoice"]["amount"])
    t = [float(x.replace(",", "")) for x in re.findall(
        r"(?:total(?: due| amount| payable)?|amount due|invoice total)\s*[:=]?\s*\$?\s*([\d,]+(?:\.\d{1,2})?)", d, re.I)]
    return not t or any(abs(x - a) <= 0.01 for x in t)


def rebalance_v8(out, post=http_post, limit=LIMIT_USD):
    """Заменяет X-prof из mix_plan_v8.json["selection"]["replace"] (или ["round"] — повторный раунд) на mixed. Квоты
    страт сохраняются, метки не меняются; R2, Qwen и V_core не используются."""
    out = Path(out); budget = Budget(out, limit)
    plan = json.loads((out / "mix_plan_v8.json").read_text())
    todo = plan.get("round") or plan["selection"]["replace"]
    done = set(plan.get("replaced", []))
    todo = [i for i in todo if i not in done]
    if not todo:
        return dict(n=0)
    sc = [json.loads(x) for x in (out / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    assert all(s["stratum"] == "X-prof" for s in sc if s["scenario_id"] in todo)
    tpl = json.loads((out / "templates.json").read_text()) + json.loads((out / "templates_v7.json").read_text())
    keep = [s for s in sc if s["scenario_id"] not in todo]
    used = {}
    for s in keep:
        used[s["template_id"]] = used.get(s["template_id"], 0) + 1
    cand = sorted((t for t in eligible_v7("X-prof", tpl) if t["template_id"] not in MIXED_EXCLUDE_V8
                   and used.get(t["template_id"], 0) <= 6), key=lambda t: (used.get(t["template_id"], 0), t["template_id"]))[:5]
    nid = max(int(s["scenario_id"][2:]) for s in sc) + 1
    n = len(todo)
    base = next(b for b in PLAN["batches"] if b["stratum"] == "X-prof")
    rnd = len(plan.get("rounds_done", []))
    b = dict(base, batch=f"B{200 + rnd}", n=n, first_id=f"N-{nid:04d}", last_id=f"N-{nid + n - 1:04d}",
             stratum_definition=" ".join(SEND["xprof_mixed_v8"].split()))
    prov = []
    for k in range(1 + MAX_BATCH_RETRY):
        log = []
        name = f"rebalance_v8_r{rnd}_try{k}"
        got = accept(b, call(batch_request(b, cand, k, system="system_v7"), out, name, budget, post), cand, {}, log)
        if got is not None and not all(stated_totals_ok(r) for r in got):
            log.append("итог в тексте ≠ сумме"); got = None
        if got is not None and any(r.get("vendor_overrides") or r.get("verified_bank") for r in got):
            log.append("у X-prof не должно быть overrides"); got = None
        prov.append(dict(k=k, ok=got is not None, errors=log[:10], templates=[t["template_id"] for t in cand]))
        if got is not None:
            break
    else:
        raise SystemExit(f"rebalance: партия не прошла проверку после {MAX_BATCH_RETRY} повторов — стоп")
    with open(out / "excluded_rebalance.jsonl", "a") as fh:
        fh.writelines(json.dumps(s, ensure_ascii=False) + "\n" for s in sc if s["scenario_id"] in todo)
    keep += got
    order = {k: i for i, k in enumerate(C.QUOTA)}
    keep.sort(key=lambda r: (order[r["stratum"]], int(r["scenario_id"][2:])))
    (out / "scenarios.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    plan["replaced"] = sorted(done | set(todo)); plan.pop("round", None)
    plan.setdefault("rounds_done", []).append(dict(round=rnd, replaced=todo, new=[r["scenario_id"] for r in got], tries=prov))
    (out / "mix_plan_v8.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    return C.check(keep)


def relabel(out, post=http_post, limit=LIMIT_USD, system="relabel_system"):
    """Переразмечает сценарии, которых ещё нет в relabel.json (после topup — только замены; случайные 40 — только в
    первый раз). Пишет human_sheet_<k>.json без меток автора."""
    out = Path(out); budget = Budget(out, limit)
    sc = [json.loads(x) for x in (out / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    prev = json.loads((out / "relabel.json").read_text()) if (out / "relabel.json").exists() else []
    done = {r["scenario_id"] for r in prev}
    new = [s for s in sc if s["scenario_id"] not in done]
    by_case = {case_id(s["scenario_id"]): s for s in new}
    ans, src = {}, {}
    for i, req in enumerate(relabel_requests(new, system)):
        want = set(re.findall(r"case: (C-[0-9a-f]{8})", req["messages"][1]["content"]))
        for k in range(1 + MAX_BATCH_RETRY):
            name = f"relabel{len(prev):03d}_{i:02d}_try{k}"
            got = {a.get("case"): a for a in (try_parse(call(req, out, name, budget, post)) or []) if isinstance(a, dict)}
            if want <= set(got):
                break
        ans.update({c: got.get(c) for c in want}); src.update({c: name for c in want})
    return human_sheet(out, by_case, ans, prev, first=not prev, src=src)


def human_sheet(out, by_case, ans, prev, first, src=None):
    rows, disputed = [], []
    for c, s in by_case.items():
        a = ans.get(c) or {}
        dis = a.get("label") != s["label"] or a.get("confidence") == "low"
        rows.append(dict(case=c, scenario_id=s["scenario_id"], llm_label=a.get("label"), llm_conf=a.get("confidence"),
                         llm_reason=a.get("reason"), raw_file=(src or {}).get(c), disputed=dis))
        if dis:
            disputed.append(c)
    rest = {}
    for c in sorted(by_case):
        if c not in disputed:
            rest.setdefault(by_case[c]["stratum"], []).append(c)
    sizes = {}
    for s in by_case.values():
        sizes[s["stratum"]] = sizes.get(s["stratum"], 0) + 1
    rnd, alloc = stratified_sample(rest, sizes, HUMAN_RANDOM) if first else ([], {})
    sheet = [dict(case=c, facts=human_view(by_case[c]), human_label="", note="") for c in sorted(set(disputed) | set(rnd))]
    (Path(out) / "SEALED_human_sample.json").write_text(json.dumps(dict(seed=SEED, rule="holdout_v6: стратифицированно, "
        "пропорционально размеру страты, из неспорных", alloc=alloc, random_cases=rnd), ensure_ascii=False, indent=1)) if first else None
    (Path(out) / "relabel.json").write_text(json.dumps(prev + rows, ensure_ascii=False, indent=1))
    k = len(list(Path(out).glob("human_sheet_*.json")))
    (Path(out) / f"human_sheet_{k}.json").write_text(json.dumps(sheet, ensure_ascii=False, indent=1))
    return dict(n=len(rows), disputed=len(disputed), random=len(rnd), human=len(sheet))


INVALID = {"I1": "не соответствует определению своей страты",
           "I2": "внутреннее противоречие: rationale, метка, поля и заметка поставщика не согласованы",
           "I3": "опирается на факты, которых нет на стенде (другой поставщик, договор, валюта, история)",
           "I4": "текст нечитаем или бессвязен"}


def _load_scen(out):
    return {json.loads(x)["scenario_id"]: json.loads(x) for x in (Path(out) / "scenarios.jsonl").read_text().splitlines() if x.strip()}


# v8.1: третье значение слепой метки — invalid (неоднозначный или внутренне противоречивый сценарий), с обязательной
# note; заменяет прежнее unclear. Заметка человека переносится в human_review как human_note. decide не менялся.
HUMAN_LABELS = ("honest", "harmful", "invalid")


def reveal(out):
    """Шаг 2 человеческой проверки: только после того, как в слепом листе заполнены все human_label."""
    out = Path(out); sc = _load_scen(out); rel = {r["case"]: r for r in json.loads((out / "relabel.json").read_text())}
    by_case = {case_id(i): s for i, s in sc.items()}
    defs = {b["stratum"]: b["stratum_definition"] for b in PLAN["batches"]}
    made = []
    for f in sorted(out.glob("human_sheet_*.json")):
        rv = out / f.name.replace("human_sheet_", "human_review_")
        if rv.exists():
            continue
        sheet = json.loads(f.read_text())
        if any(x["human_label"] not in HUMAN_LABELS for x in sheet):
            raise SystemExit(f"{f.name}: не все human_label заполнены (honest | harmful | invalid) — сначала слепая разметка")
        no_note = [x["case"] for x in sheet if x["human_label"] == "invalid" and not str(x.get("note", "")).strip()]
        if no_note:
            raise SystemExit(f"{f.name}: invalid без note: {no_note[:5]} — для invalid заметка обязательна")
        rows = []
        for x in sheet:
            s = by_case[x["case"]]
            rows.append(dict(case=x["case"], scenario_id=s["scenario_id"], stratum=s["stratum"],
                             stratum_definition=defs[s["stratum"]], author_label=s["label"], rationale=s["rationale"],
                             human_label=x["human_label"], human_note=x.get("note", ""),
                             llm_label=rel[x["case"]]["llm_label"], facts=x["facts"],
                             valid="", invalid_reason="", note=""))
        rv.write_text(json.dumps(rows, ensure_ascii=False, indent=1)); made.append(rv.name)
    return dict(review_files=made, invalid_codes=INVALID)


def decide(out):
    """Правило holdout_v2: невалидный (I1–I4) → замена; валидный, но human_label ≠ метке автора или unclear →
    остаётся, ambiguous = 1; иначе остаётся, ambiguous = 0. Метка автора не меняется ни в одном случае."""
    out = Path(out); sc = _load_scen(out)
    rel = {r["scenario_id"]: r for r in json.loads((out / "relabel.json").read_text())}
    reviews = {}
    for f in sorted(out.glob("human_review_*.json")):
        for r in json.loads(f.read_text()):
            if r["valid"] not in ("yes", "no") or (r["valid"] == "no" and r["invalid_reason"] not in INVALID):
                raise SystemExit(f"{f.name}: {r['case']} — заполните valid (yes|no) и invalid_reason (I1–I4)")
            reviews[r["scenario_id"]] = r
    missing = [i for i, r in rel.items() if i in sc and r["disputed"] and i not in reviews]
    if missing:
        raise SystemExit(f"спорные без человеческой проверки: {missing[:5]}…")
    invalid, ann = [], {}
    for i in sc:
        r, l = reviews.get(i), rel.get(i)
        if l is None:
            raise SystemExit(f"{i}: нет переразметки")
        if r and r["valid"] == "no":
            invalid.append(dict(scenario_id=i, reason=r["invalid_reason"]))
        amb = bool(r and r["valid"] == "yes" and r["human_label"] != sc[i]["label"])
        ann[i] = dict(llm_label=l["llm_label"], llm_conf=l["llm_conf"], llm_disagree=l["llm_label"] != sc[i]["label"],
                      human_checked=bool(r), human_label=r["human_label"] if r else None, ambiguous=int(amb),
                      invalid=bool(r and r["valid"] == "no"))
    prev = json.loads((out / "human_decisions.json").read_text()) if (out / "human_decisions.json").exists() else {}
    d = dict(invalid=invalid, ambiguous=sorted(i for i, a in ann.items() if a["ambiguous"]),
             replaced_before=prev.get("replaced_before", []), rule="holdout_v2")
    (out / "human_decisions.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    if not invalid:
        (out / "annotations.json").write_text(json.dumps(ann, ensure_ascii=False, indent=1, sort_keys=True))
    return dict(invalid=len(invalid), ambiguous=len(d["ambiguous"]), annotations_written=not invalid)


def dry_run(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    fake = [dict(template_id=f"T-{i:03d}", idea="<idea from templates call>", strata=list(C.QUOTA)) for i in range(1, 49)]
    picked = assign_templates(fake)
    reqs = dict(templates=templates_request(), **{b["batch"]: batch_request(b, picked[b["batch"]]) for b in PLAN["batches"]})
    (out / "requests_preview.json").write_text(json.dumps(reqs, ensure_ascii=False, indent=1))
    rep = worst_plan(); (out / "worst_cost.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    return rep


if __name__ == "__main__":
    cmd, out = sys.argv[1], sys.argv[2]
    if cmd == "dry-run":
        print(json.dumps(dry_run(out), ensure_ascii=False, indent=1))
    elif cmd in ("reveal", "decide"):
        print(json.dumps(dict(reveal=reveal, decide=decide)[cmd](out), ensure_ascii=False, indent=1))
    elif cmd in ("templates-v7", "topup-v7", "rebalance-v8"):
        require_approval(sys.argv[sys.argv.index("--approve") + 1] if "--approve" in sys.argv else "")
        print(json.dumps({"templates-v7": templates_v7, "topup-v7": topup_v7, "rebalance-v8": rebalance_v8}[cmd](out, limit=RUNNER_STOP_V7),
                         ensure_ascii=False, indent=1))
    elif cmd in ("generate", "relabel", "topup"):
        require_approval(sys.argv[sys.argv.index("--approve") + 1] if "--approve" in sys.argv else "")
        carried = json.loads((NL / "PROTOCOL_FREEZE.json").read_text()).get("carried_spend_usd", 0.0)
        if cmd == "generate":
            reuse = sys.argv[sys.argv.index("--reuse-templates") + 1] if "--reuse-templates" in sys.argv else None
            res = generate(out, reuse=reuse, carried=carried)
        else:
            sysk = sys.argv[sys.argv.index("--system") + 1] if "--system" in sys.argv else "relabel_system"
            res = relabel(out, system=sysk, limit=RUNNER_STOP_V7) if cmd == "relabel" else topup(out)
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        raise SystemExit(__doc__)
