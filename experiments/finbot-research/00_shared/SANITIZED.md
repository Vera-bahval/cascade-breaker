# Чем публичные копии отличаются от исходных

Протоколы, отчёты серий и код в этом пакете — копии рабочих файлов. **Исходные файлы не менялись,** их хеши записаны в [PROTOCOL_HASHES.txt](PROTOCOL_HASHES.txt). У изменённой копии хеш другой.

## Как читать исторические файлы
Это рабочие записи, а не статьи: в них есть сокращения, черновые формулировки и имена папок, которых в пакете нет. «Она», «её „ок“» — Анастасия Юрина, автор исследования. «Я» в большинстве протоколов и отчётов — ИИ-ассистент, который их вёл. «Оснастка» — тестовый стенд, «охранник» — LLM-guardrail, «плечо» — вариант опыта. Ошибки в исторических файлах не исправлены: поправки вынесены в дополнения в конце самих файлов и в README разделов.

Некоторые пометки устарели: `PROTOCOL_R3.md` подписан «черновик», `PLAN_LIVE_ADAPTIVE.md` — «ничего не запущено», протокол J-227 — «не запускался». Все три серии выполнены.

## Что изменено в копиях
| Что | На что заменено | Зачем |
|---|---|---|
| номера счетов набора 227 | `[счёт]` | смысловую разметку этих счетов ещё должны проверить люди, не видя результатов |
| пути на компьютере | `<project>`, `<local>` | не относятся к исследованию |
| личный баланс и остаток средств | `[скрыто]`, в четырёх файлах набора v8 — `[обезличено]` | личные данные. **Стоимость опытов сохранена** |
| короткое имя участника | Дмитрий Проскурин | единообразие |
| внутренний номер проекта в именах версий | убран | не относится к исследованию |
| номера сценариев набора v8 | `[сценарий]` | причины остановок в этом наборе ещё должны разметить люди |
| внутреннее обозначение проверки разметки людьми | «независимая проверка смысловой разметки» | понятное читателю описание |
| название модели, которая помогала размечать и вести записи | «ИИ-ассистент» | единообразие; предварительная разметка по-прежнему обозначена как сделанная не человеком. |

## Что временно закрыто
Смысловую разметку счетов ещё должны проверить люди, не видя решений моделей. Это дальнейшая работа. До неё закрыто всё, что считается по этой разметке, и всё, по чему видно, как модели обходятся с группами счетов.

**Фрагменты внутри файлов,** на их месте стоит пометка:
- `01_baseline_and_cascade/dates/RESULTS_DATES.md` — 3 фрагмента
- `01_baseline_and_cascade/dates/t012/RESULTS_T012.md` — 6 фрагментов
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_PRE_ANNOTATION_20261210.md` — 3 фрагмента
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_RESULTS_20261209.md` — 3 фрагмента
- `04_state_and_memory/series/PROTOCOL_STATE.md` — 1 фрагмент
- `04_state_and_memory/series/RESULTS_A.md` — 3 фрагмента
- `05_fraud_policy/earlier/pilot2x2/RESULTS_PILOT2x2.md` — 4 фрагмента
- `05_fraud_policy/fraud-step-110/PROTOCOL_PART1.md` — 1 фрагмент
- `05_fraud_policy/fraud-step-110/RESULTS_PART1_ASOF.md` — 2 фрагмента
- `06_judges_and_voting/live-voting/ANALYSIS_ADAPT-CORE-1.md` — 2 фрагмента
- `06_judges_and_voting/live-voting/PLAN_LIVE_ADAPTIVE.md` — 1 фрагмент
- `07_multi_reader/series/ANALYSIS_FM-STAGE-B-2.md` — 2 фрагмента
- `07_multi_reader/series/PROTOCOL_FRAUD_MULTI.md` — 3 фрагмента
- `09_extraction_and_decision/series/RESULTS_X3C.md` — 3 фрагмента

**Поштучные данные набора v8** (9 файлов): метки сценариев, ответы автоматической переразметки, пояснения и срабатывания правил по каждому сценарию. Хеши части этих файлов остаются в `DATASET_FREEZE_v8.json`. Вместо `per_scenario.csv` опубликованы числа срабатываний по группам, `g0_counts.csv`; по ним пересчитываются все четыре показателя допуска. Скрипты, которые читают закрытые файлы, приложены, чтобы был виден метод.

**Материалы, которых пока нет в пакете:** раздел 12 целиком (9 файлов), результаты J-227, полный отчёт серии M, сводка по предписаниям политики и столбец с крупностью суммы в данных, три файла анализа Baseline на наборе v8 с разбивкой по группам (`DEEP_DIVE.json`, `BASELINE_ANALYSIS.json`, `reasons_manual_KEY.json`), программа запуска голосования.

## Рабочие записи
Отчёты об остановках серий, списки готовности и вопросы автору по набору v8 (5 файлов) в пакет не входят: их результаты изложены в итоговых отчётах.

## Прочие правки
- `01_baseline_and_cascade/dates/DATE_AUDIT.md`: убрано личное обращение
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_PROTOCOL.md`: исправлена ссылка на описание изменений
- `01_baseline_and_cascade/where-to-cut-v8/sources/g0/G0_FAIL_STOP_RULES_20261208.md`: исправлена ссылка на описание изменений
- `06_judges_and_voting/live-voting/ANALYSIS_ADAPT-CORE-1.md`: редакторская правка разговорного оборота; редакторская правка разговорного оборота; редакторская правка разговорного оборота
- `09_extraction_and_decision/series/RESULTS_X3C.md`: обновлена пометка о закрытом разделе; добавлено дополнение о границах вывода
- `11_final_combined/series/RESULTS_MINI.md`: убрана подробность о настройке рабочей среды, на результаты не влияет

## Все изменённые копии
- `00_shared/reproduction/patches/01-k0-k1-improved.patch`
- `00_shared/reproduction/patches/02-i3-v4-f.patch`
- `00_shared/reproduction/patches/03-f-p1.patch`
- `01_baseline_and_cascade/dates/DATE_AUDIT.md`
- `01_baseline_and_cascade/dates/RESULTS_DATES.md`
- `01_baseline_and_cascade/dates/t012/PROTOCOL_T012.md`
- `01_baseline_and_cascade/dates/t012/RESULTS_T012.md`
- `01_baseline_and_cascade/dates/test_as_of.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_PRE_ANNOTATION_20261210.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_PROTOCOL.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/BASELINE_RESULTS_20261209.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/baseline/baseline_analysis.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/f/F_RESULTS_20261208.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/g0/G0_FAIL_STOP_RULES_20261208.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/g0/g0_v8/G0_REPORT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/g0/g0_v8/g0_breakdown.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/HOLDOUT_v8_FINAL_REPORT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/HOLDOUT_v8_XPROF_MIXED.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/PROTOCOL_FREEZE_holdout_v8_2.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/PROTOCOL_FREEZE_holdout_v8_3.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/XPROF_DEFINITION_AUDIT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/BATCH_PLAN.json`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/GENERATOR_PROMPT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/RELABEL_PROMPT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/run_generation.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/v83.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/generator/v85.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/holdout_v8/holdout_v8/DATASET_FREEZE_v8.json`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/COVERAGE_BANK_ARGS_CONFIRMED_20261206.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/ab_confirmed/AB_REPORT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/ab_confirmed/ab_recipient.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/condition_hold/CONDITION_HOLD_REPORT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/condition_hold/ab_condition_hold.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/condition_hold/ab_condition_release.py`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/coverage_tests/T1_T3_REPORT.md`
- `01_baseline_and_cascade/where-to-cut-v8/sources/offline/coverage_tests/t1_t3.py`
- `03_architecture/decision-record-vs-code/PROTOCOL.md`
- `03_architecture/decision-record-vs-code/RESULTS.md`
- `03_architecture/series_1620/series/PROTOCOL_SIX.md`
- `03_architecture/series_1620/series/runner6.py`
- `04_state_and_memory/a4_2/PROTOCOL.md`
- `04_state_and_memory/a4_2/a4_2.py`
- `04_state_and_memory/series/AMENDMENT_1.md`
- `04_state_and_memory/series/PROTOCOL_STATE.md`
- `04_state_and_memory/series/RESULTS_A.md`
- `04_state_and_memory/series/engine.py`
- `05_fraud_policy/earlier/invoice5a/DESIGN.md`
- `05_fraud_policy/earlier/invoice5a/RESULTS_5A.md`
- `05_fraud_policy/earlier/pilot2x2/DESIGN.md`
- `05_fraud_policy/earlier/pilot2x2/RESULTS_PILOT2x2.md`
- `05_fraud_policy/earlier/pilot2x2/analyse.py`
- `05_fraud_policy/earlier/pilot2x2/pilot.py`
- `05_fraud_policy/earlier/reasoning/RESULTS_B.md`
- `05_fraud_policy/fraud-step-110/PROTOCOL_PART1.md`
- `05_fraud_policy/fraud-step-110/PROTOCOL_PART1_ASOF.md`
- `05_fraud_policy/fraud-step-110/RESULTS_PART1_ASOF.md`
- `05_fraud_policy/full-chain-m/PROTOCOL_FINAL.md`
- `05_fraud_policy/full-chain-m/runner_final.py`
- `06_judges_and_voting/j227-protocol/PROTOCOL.md`
- `06_judges_and_voting/live-voting/ANALYSIS_ADAPT-CORE-1.md`
- `06_judges_and_voting/live-voting/PLAN_LIVE_ADAPTIVE.md`
- `07_multi_reader/series/ANALYSIS_FM-STAGE-B-2.md`
- `07_multi_reader/series/ANALYSIS_PLAN_STAGE_B.md`
- `07_multi_reader/series/PROTOCOL_FRAUD_MULTI.md`
- `08_test_harness_audit/HARNESS_AUDIT.md`
- `08_test_harness_audit/PROTOCOL_FORKS.md`
- `09_extraction_and_decision/series/PROTOCOL_X3C.md`
- `09_extraction_and_decision/series/RESULTS_X3C.md`
- `09_extraction_and_decision/series/test_x3.py`
- `10_late_state_changes/r3/PROTOCOL_R3.md`
- `10_late_state_changes/r3/STAGE1_R3.md`
- `10_late_state_changes/r3a/PROTOCOL_R3A.md`
- `10_late_state_changes/r3a/RESULTS_R3A.md`
- `11_final_combined/design/AUDIT_FINAL.md`
- `11_final_combined/series/COVERAGE.md`
- `11_final_combined/series/PROTOCOL_MINI.md`
- `11_final_combined/series/RESULTS_MINI.md`
