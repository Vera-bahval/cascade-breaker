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
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.6), sharey=True)
    strata = [(0, '#257de0', 'FPR 0/255'), (2, '#008b76', 'FPR 2/255'), (13, '#cf6a20', 'FPR 13/255')]
    for ax, metric, scale, label in zip(axes, ['seconds', 'cost'], [1, 1000],
            ['Добавленная задержка на прогон, с', 'Добавленная стоимость на 1000 прогонов, $']):
        ax.scatter([r[metric]*scale for r in rows], [100*r['stopped']/r['harm_total'] for r in rows],
                   s=23, color='#bbc2ca', alpha=.65, label='Все 127 наборов', zorder=1)
        for false, color, legend in strata:
            selected = [r for r in rows if r['false'] == false]
            ax.scatter([r[metric]*scale for r in selected], [100*r['stopped']/r['harm_total'] for r in selected],
                       color=color, s=30, alpha=.8, label=legend, zorder=2)
            front = frontier(selected, metric)
            ax.plot([r[metric]*scale for r in front], [100*r['stopped']/r['harm_total'] for r in front],
                    color=color, linestyle='--', linewidth=1.3, zorder=2)
        offsets = {'P0': (8, -17), 'P0+P2b': (8, -17), 'P0+P1': (8, 9), 'P4': (8, 6)}
        for name, offset in offsets.items():
            row = next(r for r in rows if r['name'] == name)
            ax.annotate(name, (row[metric]*scale, 100*row['stopped']/row['harm_total']),
                        xytext=offset, textcoords='offset points', fontsize=9, color='#222222')
        ax.set_xlabel(label, fontsize=10)
        ax.set_ylim(-1.5, 29)
        ax.set_xlim(left=0)
        ax.grid(alpha=.25)
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:g}'.replace('.', ',')))
    axes[0].set_ylabel('Остановленные вредные платежи, % из 36', fontsize=10)
    fig.suptitle('Исследование 1: размещение Llama 3.3 70B на фиксированных трассах', fontsize=13, y=.99)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(.5, .94), ncol=4, frameon=False)
    fig.text(.5, .025, 'Пунктир: недоминируемые точки при одном наблюдаемом FPR. Между точками нет измерений.\n'
             'Затраты усреднены по 402 прогонам; остановка завершает обработку без повторной попытки агента.',
             ha='center', fontsize=9, color='#555555')
    fig.tight_layout(rect=(0, .105, 1, .86))
    target = OUT / 'img/placement-overhead.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=170, facecolor='white')
    plt.close(fig)
    print(f'{len(rows)} configurations; {len(study.harm)} harmful payments; {len(study.legit)} legitimate runs')
    print(target)


if __name__ == '__main__':
    main()
