"""Plot each prompt mode separately from centroid_by_turn.csv.

Wide, short charts. Y axis starts at 0.4 and drops to the next 0.1 step
for charts that have lower values. X axis shows even turns only."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


COLORS = {'American': '#2878b5', 'Chinese': '#d55e00', 'French': '#009e73'}
MODES = ('prompt-prepend', 'prompt-prepend-once')
DEFAULT_FOLDER = Path(__file__).resolve().parents[1] / 'analysis_outputs'

FIG_SIZE = (14, 4.5)         # width, height in inches
DEFAULT_Y_MIN, Y_MAX = 0.2, 1.02
Y_PADDING = 0.02             # space between the lowest point and the axis


def choose_y_min(lowest):
    """Return 0.4, or a lower 0.1 step if the data would not fit."""
    if lowest >= DEFAULT_Y_MIN + Y_PADDING:
        return DEFAULT_Y_MIN
    return np.floor((lowest - Y_PADDING) * 10) / 10


def generate_graphs(folder):
    data = pd.read_csv(folder / 'centroid_by_turn.csv')
    keys = ['model', 'topic', 'turn']
    columns = ['baseline', *(f'{persona} | {mode}' for mode in MODES for persona in COLORS)]
    if data.empty or data[keys].isna().any().any() or data.duplicated(keys).any():
        raise ValueError('Expected one row per model, topic and turn.')
    if not np.isfinite(data[columns]).all().all():
        raise ValueError('Missing or invalid centroid similarity scores.')

    output = folder / 'separate graphs zoomed'
    count = 0
    for (model, topic), turns in data.groupby(['model', 'topic']):
        turns = turns.sort_values('turn')
        for mode in MODES:
            directory = output / mode
            directory.mkdir(parents=True, exist_ok=True)

            lowest = turns[[f'{p} | {mode}' for p in COLORS]].min().min()
            y_min = choose_y_min(lowest)
            if y_min != DEFAULT_Y_MIN:
                print(f'NOTE: {model} {topic} {mode} has values down to '
                      f'{lowest:.2f}. Y-axis minimum set to {y_min:.1f}.')
            y_ticks = np.round(np.arange(y_min, 1.01, 0.1), 1)

            fig, ax = plt.subplots(figsize=FIG_SIZE, layout='constrained')
            try:
                ax.plot(turns.turn, turns.baseline, color='#333333', linestyle=':',
                        label='Baseline (self-similarity)', linewidth=2)
                for persona, color in COLORS.items():
                    ax.plot(turns.turn, turns[f'{persona} | {mode}'], color=color,
                            marker='o' if mode == 'prompt-prepend' else '^',
                            linestyle='-' if mode == 'prompt-prepend' else '--',
                            linewidth=2, label=persona)
                ax.set(title=f'{model.title()} · {topic.title()} · {mode}',
                       xlabel='Conversation turn',
                       ylabel='Cosine similarity to baseline',
                       ylim=(y_min, Y_MAX),
                       yticks=y_ticks,
                       xticks=[t for t in turns.turn if t % 2 == 0])
                ax.spines[['top', 'right']].set_visible(False)
                ax.grid(axis='y', alpha=.25)
                ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.28),
                          ncols=4, frameon=False)
                fig.savefig(directory / f'{model}__{topic}__{mode}.png', dpi=180)
            finally:
                plt.close(fig)
            count += 1
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis-folder', type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    print(f"Saved {generate_graphs(args.analysis_folder)} graphs in "
          f"{args.analysis_folder / 'separate graphs zoomed'}")
