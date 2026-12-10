"""Plot prompt-prepend and prompt-prepend-once on one chart.

Each mode is one line: the mean of the American, Chinese and French
centroid similarities. One chart for each model and topic.
Wide, short charts. X axis shows even turns only."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


PERSONAS = ('American', 'Chinese', 'French')
MODES = {
    'prompt-prepend': {'color': '#7b3294', 'marker': 'o', 'linestyle': '-'},
    'prompt-prepend-once': {'color': '#e6a100', 'marker': '^', 'linestyle': '--'},
}
DEFAULT_FOLDER = Path(__file__).resolve().parents[1] / 'analysis_outputs'

FIG_SIZE = (14, 4.5)         # width, height in inches
Y_MIN, Y_MAX = 0.2, 1.02
Y_TICKS = np.round(np.arange(Y_MIN, 1.01, 0.1), 1)


def generate_graphs(folder):
    data = pd.read_csv(folder / 'centroid_by_turn.csv')
    keys = ['model', 'topic', 'turn']
    columns = ['baseline', *(f'{persona} | {mode}' for mode in MODES for persona in PERSONAS)]
    if data.empty or data[keys].isna().any().any() or data.duplicated(keys).any():
        raise ValueError('Expected one row per model, topic and turn.')
    if not np.isfinite(data[columns]).all().all():
        raise ValueError('Missing or invalid centroid similarity scores.')

    # One mean line for each mode: average of the three personas.
    for mode in MODES:
        data[f'mean | {mode}'] = data[[f'{p} | {mode}' for p in PERSONAS]].mean(axis=1)

    output = folder / 'averaged persona graphs'
    output.mkdir(parents=True, exist_ok=True)
    count = 0
    for (model, topic), turns in data.groupby(['model', 'topic']):
        turns = turns.sort_values('turn')

        lowest = turns[[f'mean | {mode}' for mode in MODES]].min().min()
        if lowest < Y_MIN:
            print(f'WARNING: {model} {topic} has values down to {lowest:.2f}. '
                  'They are below the y-axis minimum.')

        fig, ax = plt.subplots(figsize=FIG_SIZE, layout='constrained')
        try:
            ax.plot(turns.turn, turns.baseline, color='#333333', linestyle=':',
                    label='Baseline (self-similarity)', linewidth=2)
            for mode, style in MODES.items():
                ax.plot(turns.turn, turns[f'mean | {mode}'], linewidth=2,
                        label=f'{mode} (mean of 3 personas)', **style)
            ax.set(title=f'{model.title()} · {topic.title()} · mean of 3 personas',
                   xlabel='Conversation turn',
                   ylabel='Cosine similarity to baseline',
                   ylim=(Y_MIN, Y_MAX),
                   yticks=Y_TICKS,
                   xticks=[t for t in turns.turn if t % 2 == 0])
            ax.spines[['top', 'right']].set_visible(False)
            ax.grid(axis='y', alpha=.25)
            ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.28),
                      ncols=3, frameon=False)
            fig.savefig(output / f'{model}__{topic}__averaged.png', dpi=180)
        finally:
            plt.close(fig)
        count += 1
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis-folder', type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    print(f"Saved {generate_graphs(args.analysis_folder)} graphs in "
          f"{args.analysis_folder / 'averaged persona graphs'}")
