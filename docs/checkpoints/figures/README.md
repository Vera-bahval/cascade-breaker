# Рисунки итогового отчёта

`python plot_figures.py` строит рисунки 05 и 09 по `figures.csv` (нужен matplotlib). Остальные подготовлены при редактировании отчёта; отдельный код их построения не сохранён, поэтому ниже указаны данные, по которым их можно проверить. Пути — от корня репозитория, `RC` — `experiments/finbot-research/00_shared/recalculation`.

| Файл | Что показано | Источник чисел |
|---|---|---|
| `00-map.png` | схема трёх направлений | схема, данных нет |
| `01-flow.png` | маршрут счёта и точки контроля | схема, данных нет |
| `02-flag.png` | оплата с флагом Fraud и без него | `RC/data/chain.csv`, серии 1620 и M; проверка — `RC/analyse.py` |
| `03-cost.png` | время и стоимость, K0 → Improved | `RC/data/chain.csv`, серия 1620; `RC/metrics_by_series.csv` |
| `04-policy.png` | вредные оплаты и неоплата в серии M | `RC/data/chain.csv`, серия M; `RC/metrics_by_series.csv` |
| `05-points.png` | семь точек контроля | `figures.csv`; исходная таблица — `docs/results/llm-guard-sets-direct.md` |
| `06-early.png` | FINAL-мини | `RC/data/two_controls.csv`; отчёт — `experiments/finbot-research/11_final_combined/series/RESULTS_MINI.md` |
| `07-builds.png` | развитие сборок | схема, данных нет |
| `08-policy-effects.png` | разницы HARM и LOST относительно I3 | `experiments/finbot-research/PLANNED_COMPARISONS.md` (LOST), `RC/expected_output.txt` (HARM) |
| `09-tuning.png` | эффект V4 без счетов настройки | `figures.csv`; данные — `RC/data/chain.csv` |
