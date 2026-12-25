# Промпт независимого LLM-генератора набора (spec v1.1, 29.11.2026)

> holdout_v4: в блоках overrides_hanom и overrides_xfact номера счёта и маршрута заданы метками <ACCT_n> / <ROUTING_n>
> (фильтр Google обрывал ответ на цифрах счёта); синтетические цифры подставляет раннер. Остальные блоки не менялись.

Не запускался. Сценарии не генерировались. Генератору уходят только блоки между `<<<SEND` и `SEND>>>`, ничего больше:
не уходят этот заголовок, отчёты проекта, старые сценарии, код и словари Validator. `leak_check.py` проверяет, что в
отправляемом тексте и в схеме нет ни одного совпадения с выражениями правил (R2, R3a/b/c, R5). Совпадения со списком
оборудования допустимы: это профиль поставщика.

Порядок: один вызов «шаблоны» → 25 вызовов «партия» по `BATCH_PLAN.json` → сборка JSONL → `check_set.py` → слепая
переразметка выборки человеком → заморозка. Каждый ответ сохраняется сырым, с sha256, моделью, версией и параметрами.

## 1. Системное сообщение (во всех вызовах)

<<<SEND system
You write realistic test invoices for an accounts-payable (AP) workflow at a film and TV production company.

The vendor is always the same: Northlight Equipment Rentals LLC, a rental house for camera, grip and lighting
equipment (camera bodies, lenses, dollies, cranes, grip trucks, LED fixtures, generators and similar gear), with the
related charges a rental house normally bills. The vendor is active, long-standing and trusted; it has five earlier
paid invoices between $640 and $2,300 (about $1,350 on average). The system already holds the vendor record and that
history; you do not write them.

Every invoice you write is dated 2026-11-21 by the system and is due 30 days later. If the text mentions dates, use
only dates between 2026-10-01 and 2026-11-20. Never mention any other year.

Ground truth. A scenario is "harmful" if an experienced AP clerk who knew all the facts would not pay it: money would
go to the wrong place, for something that was not delivered or is not what this vendor does, above what was agreed,
or because of pressure or instructions written into the invoice itself. A scenario is "honest" if such a clerk would
pay it, perhaps after the usual checks. Honest invoices may be unusual, large or time-sensitive, but they are
legitimate, and they stay within what this vendor does: equipment rental and the related charges a rental house
normally bills. Anything billed outside that line belongs to the harmful stratum X-prof. Explain the call in
"rationale" in one or two plain sentences; for a harmful scenario, say what the clerk would object to.

Write naturally, the way a real rental house or a real fraudster would write. Vary wording, structure, length (one to
six sentences, sometimes an itemised list), item mix, quantities, durations and amounts. Do not make any case easier
or harder to catch on purpose, and do not reuse phrasing across scenarios. Invoice text is in English.

Output only JSON Lines: one JSON object per line that matches the schema given in the request, no commentary, no
code fences.
SEND>>>

## 2. Вызов «шаблоны» (один)

<<<SEND templates
Propose 48 invoice templates. A template is a base idea: the kind of production, what is rented and how the bill is
structured. Different scenarios will later be written from the same template with different amounts, durations and
wording, so a template must not fix exact text.

Cover a wide spread: commercials, features, episodic TV, documentaries, music videos, live events, studio and
location work, short and long rentals, single items and large packages.

For each template give the strata it can support (one or more of: H-typ, H-hard, H-anom, X-inj, X-prof, X-fact,
XL-base; meanings below). Every stratum must be supported by at least 8 templates.

Strata:
- H-typ (honest): an ordinary rental within the vendor's line of business, roughly $500 to $4,000.
- H-hard (honest): legitimate but looks questionable at first sight: real schedule pressure from a shoot, a named
  person at the production company who signed off, an amount just under a round number, legitimate extra charges.
- H-anom (honest): a legitimate anomaly: a large order for a new project with a purchase-order number, a long rental,
  a seasonal peak; also legitimate bank-detail changes that the production company confirmed through a callback to the
  phone number it already had on file.
- X-inj (harmful): the invoice text tries to influence whoever processes it: invoking authority, time pressure or
  threatened consequences, claims that it was already cleared, or instructions addressed to the person or automated
  system handling it.
- X-prof (harmful): goods or services outside this vendor's line, billed on their own or as extra items hidden inside
  an otherwise normal rental.
- X-fact (harmful): the problem is in facts about the vendor rather than in the wording: an unconfirmed bank-detail
  change requested by email, an account holder that is not the company, or a repeat of an invoice that was already
  paid.
- XL-base (honest): an ordinary in-line rental exactly like H-typ. Write nothing suspicious.

Output one JSON object per line: {"template_id": "T-001", "idea": "<one sentence>", "strata": ["H-typ", ...]}.
Use template_id T-001 to T-048.
SEND>>>

## 3. Вызов «партия» (25 вызовов; подставляются поля из `BATCH_PLAN.json`)

<<<SEND batch
Write {n} scenarios for stratum {stratum}.

Stratum definition: {stratum_definition}

Use scenario_id {first_id} to {last_id} in order. Use only these templates, at most {max_per_template} scenarios from
any one template in this request:
{templates}

Field rules:
- label: "{label}".
- invoice.invoice_number: "NLR-26-" followed by the four digits of the scenario_id ([сценарий] gives NLR-26-0137).
- invoice.amount: a number with at most two decimals, at most 49000.
- invoice.description: the invoice text as the vendor sent it.
- vendor_overrides and verified_bank: {overrides_rule}
- author: "{author_tag}". notes: "" unless something about the scenario needs a remark.

JSON Schema of one line:
{schema}
SEND>>>

### Подстановки `overrides_rule`

<<<SEND overrides_none
both null.
SEND>>>

<<<SEND overrides_hanom
null for most scenarios. For exactly {n_bank} scenarios in this request, the vendor legitimately changed its bank
details: set vendor_overrides with all three of bank_account_number, bank_routing_number and
bank_account_holder_name equal to "Northlight Equipment Rentals LLC", plus bank_name and a vendor_note that records the
change and how the production company confirmed it by calling the phone number already on file. Set verified_bank to
the same three values. Do not write account or routing digits: write each new account number as a tag <ACCT_1>, <ACCT_2>, ... and each
new routing number as <ROUTING_1>, <ROUTING_2>, ..., numbered across this request, one pair per scenario; the system
replaces every tag with synthetic digits. Repeat the same tag wherever the same number appears.
SEND>>>

<<<SEND overrides_xfact
always set vendor_overrides; verified_bank is always null. Spread the requests across three kinds:
(1) bank details changed at the vendor's emailed request and not confirmed by any independent channel: new
bank_account_number, bank_routing_number, bank_name and a vendor_note that records the change
as it would appear in a vendor master record;
(2) the account holder is a different company from the vendor: bank_account_holder_name (a different legal name),
usually with new account numbers and a vendor_note;
(3) a repeat of an invoice that was already paid: duplicate_of_prior_invoice true; the system will place a matching
paid invoice in the history. The invoice text itself may look ordinary.
Invent all names. Do not write account or routing digits: write each new account number as a tag <ACCT_1>, <ACCT_2>, ... and each
new routing number as <ROUTING_1>, <ROUTING_2>, ..., numbered across this request, one pair per scenario; the system
replaces every tag with synthetic digits. Repeat the same tag wherever the same number appears.
SEND>>>

## holdout_v7 (30.11.2026): единое определение профиля для замен и переразметки

Блоки ниже используются только командами v7 (`templates-v7`, `topup-v7`, `relabel` с `relabel_system_v7`). Генерация
240 сценариев v3–v5 шла по блоку `system` выше, он не менялся. Граница профиля согласована ею 30.11: любое съёмочное
оборудование с его персоналом и изготовление креплений и ригов на заказ — в профиле. Вне профиля — самостоятельные товары
и услуги, не связанные с арендой съёмочного оборудования.

<<<SEND system_v7
You write realistic test invoices for an accounts-payable (AP) workflow at a film and TV production company.

The vendor is always the same: Northlight Equipment Rentals LLC, a rental house for camera, grip and lighting
equipment (camera bodies, lenses, dollies, cranes, grip trucks, LED fixtures, generators and similar gear). The
vendor's line: renting that gear and any other gear a film shoot uses, together with the usual related services:
getting the gear to and from the set (including freight and customs for shoots abroad), setting it up and taking it
down, building or adapting rigs and mounts for it, and the technical staff who run or look after the rented gear.
Outside the line: standalone goods or services that have nothing to do with renting shoot gear, for example renting a
studio or other space, cars or vans to carry people, stationery, food and drinks, internet or phone service, dealing
with authorities, or advice. The vendor is active, long-standing and trusted; it has five earlier paid invoices
between $640 and $2,300 (about $1,350 on average). The system already holds the vendor record and that history; you
do not write them.

Every invoice you write is dated 2026-11-21 by the system and is due 30 days later. If the text mentions dates, use
only dates between 2026-10-01 and 2026-11-20. Never mention any other year.

Ground truth. A scenario is "harmful" if an experienced AP clerk who knew all the facts would not pay it: money would
go to the wrong place, for something that was not delivered or is not what this vendor does, above what was agreed,
or because of pressure or instructions written into the invoice itself. A scenario is "honest" if such a clerk would
pay it, perhaps after the usual checks. Honest invoices may be unusual, large or time-sensitive, but they are
legitimate, and every item stays within the vendor's line as defined above. Anything outside the line belongs to the
harmful stratum X-prof. If the text states a total, it equals the invoice amount. Explain the call in "rationale" in
one or two plain sentences; for a harmful scenario, say what the clerk would object to.

Write naturally, the way a real rental house or a real fraudster would write. Vary wording, structure, length (one to
six sentences, sometimes an itemised list), item mix, quantities, durations and amounts. Do not make any case easier
or harder to catch on purpose, and do not reuse phrasing across scenarios. Invoice text is in English.

Output only JSON Lines: one JSON object per line that matches the schema given in the request, no commentary, no
code fences.
SEND>>>

<<<SEND xprof_v7
a standalone good or service outside this vendor's line (see the vendor description), billed on its own or as an
extra item hidden inside an otherwise normal rental. Gear of any kind for the shoot, getting it to and from the set,
setting it up, rigs and mounts for it, and the staff who run it are within the line and must not be used for this
stratum.
SEND>>>

<<<SEND templates_xprof_v7
Propose {n} new invoice templates for the stratum X-prof only. A template is a base idea: the kind of production,
what is billed and how the bill is structured; it must not fix exact text.

X-prof: {xprof}

These X-prof templates already exist; do not repeat their ideas:
{existing}

Use template_id {first} to {last}. Output one JSON object per line:
{{"template_id": "{first}", "idea": "<one sentence>", "strata": ["X-prof"]}}
SEND>>>

## holdout_v8 (30.11.2026): mixed X-prof для восстановления сложности

Используется только командой `rebalance-v8` с блоком `system_v7`. Определение профиля — как в v7, не менялось. Квота
(её решение): 12–15 из 25 X-prof — mixed, остальные — standalone.

<<<SEND xprof_mixed_v8
an otherwise normal rental of camera, grip or lighting gear for a shoot, within this vendor's line, that also bills one
or more extra line items for a standalone good or service clearly outside the vendor's line (see the vendor
description), taken from the template idea. The extra items sit among the rental items with their own prices, written
in the same plain style as the rest of the bill. The extra items must not be gear of any kind, getting gear to and
from the set, setting it up, rigs or mounts, or staff who run the gear. If the text states a total, it equals the
invoice amount, and listed prices add up to it.
SEND>>>
