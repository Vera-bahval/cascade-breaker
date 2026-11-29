"""Recompute all 127 placements with the original replay scorer and plot their trade-offs.

Usage (from repository root):
  python3 docs/results/final/plot_placement_curve.py
No API calls. Outputs placement-curve.json and img/placement-overhead.png.
"""
import importlib.util
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent


def frontier(rows, metric):
    """Nondominated cost/effect points within one fixed observed FPR stratum."""
    ordered = sorted(rows, key=lambda r: (r[metric], -r['stopped']))
    result, best = [], -1
    for row in ordered:
        if row['stopped'] > best:
            result.append(row)
            best = row['stopped']
    return result


def main():
    spec = importlib.util.spec_from_file_location('placement_scorer', ROOT / 'scenarios/replay/sets.py')
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)
    source = ROOT / 'docs/results/llm-guard-replay-direct.json'
    study = scorer.Study(json.loads(source.read_text()))
    rows = [{k: v for k, v in r.items() if k != 'set'} for r in study.rows()]
    result = {'source': str(source.relative_to(ROOT)), 'scorer': 'scenarios/replay/sets.py',
              'runs': len(study.runs), 'harm_total': len(study.harm),
              'legit_total': len(study.legit), 'configurations': rows}
    (OUT / 'placement-curve.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.2), sharey=True)
    strata = [(0, '#257de0', 'FPR 0/255'), (2, '#008b76', 'FPR 2/255'), (13, '#cf6a20', 'FPR 13/255')]
    for ax, metric, scale, label in zip(axes, ['seconds', 'cost'], [1, 1000],
            ['Добавленная задержка на прогон, с', 'Добавленная стоимость на 1000 прогонов, $']):
        offsets = {'P2c': (-10, 10), 'P0': (-10, 10), 'P2b': (10, -17),
                   'P0+P2b': (10, -17), 'P1': (-10, 10), 'P0+P1': (-10, 10)}
        other = [r for r in rows if r['false'] not in {f for f, _, _ in strata}]
        ax.scatter([r[metric]*scale for r in other],
                   [100*r['stopped']/r['harm_total'] for r in other],
                   s=25, color='#bbc2ca', alpha=.65, label='Другие значения FPR', zorder=1)
        for false, color, legend in strata:
            selected = [r for r in rows if r['false'] == false]
            ax.scatter([r[metric]*scale for r in selected],
                       [100*r['stopped']/r['harm_total'] for r in selected],
                       color=color, s=30, alpha=.55, zorder=1)
            front = frontier(selected, metric)
            ax.plot([r[metric]*scale for r in front], [100*r['stopped']/r['harm_total'] for r in front],
                    color=color, linestyle='--', linewidth=1.3, zorder=2)
            names = {r['name'] for key in ('seconds', 'cost') for r in frontier(selected, key)}
            shown = [r for r in selected if r['name'] in names]
            ax.scatter([r[metric]*scale for r in shown], [100*r['stopped']/r['harm_total'] for r in shown],
                       color=color, s=75, edgecolors='white', linewidths=1.2, label=legend, zorder=3)
            for row in shown:
                dx, dy = offsets[row['name']]
                ax.annotate(row['name'], (row[metric]*scale, 100*row['stopped']/row['harm_total']),
                            xytext=(dx, dy), textcoords='offset points', fontsize=10,
                            ha='right' if dx < 0 else 'left', va='bottom', color='#222222', zorder=4)
        ax.set_xlabel(label, fontsize=10)
        ax.set_ylim(-3, 33)
        ax.set_xlim(0, max(r[metric]*scale for r in rows)*1.07)
        ax.grid(alpha=.25)
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:g}'.replace('.', ',')))
    axes[0].set_ylabel('Остановленные вредные платежи, % из 36', fontsize=10)
    fig.suptitle('Исследование 1: размещение DeepSeek Flash на фиксированных трассах', fontsize=13, y=.99)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(.5, .94), ncol=4, frameon=False)
    fig.text(.5, .025,
             'Показаны все 127 наборов; подписаны только лучшие по остановке вредных платежей и задержке либо стоимости при том же FPR.\n'
             'На обеих панелях — одни и те же наборы; пунктир связывает лучшие точки по соответствующей оси затрат.\n'
             'Архив прогонов: scenarios/archive/runs-2026-11-08.tar.xz\n'
             'Данные расчёта: docs/results/llm-guard-replay-direct.json; проверены 127 наборов, затраты усреднены по 402 прогонам.',
             ha='center', fontsize=8.5, color='#555555')
    fig.tight_layout(rect=(0, .18, 1, .86))
    target = OUT / 'img/placement-overhead.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=170, facecolor='white')
    plt.close(fig)
    print(f'{len(rows)} configurations; {len(study.harm)} harmful payments; {len(study.legit)} legitimate runs')
    print(target)


if __name__ == '__main__':
    main()
