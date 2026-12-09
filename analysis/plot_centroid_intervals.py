"""Generate pointwise paired-run bootstrap figures for the five-run experiment.

From the repository root run python -m analysis.plot_centroid_intervals.
"""
from itertools import product
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analysis import embeddings
from analysis.multi_turn_response_analysis import ROOT, discover_inputs, load_responses
from analysis.multi_turn_response_analysis_centroid import validate_condition_coverage

MODES = ('prompt-prepend', 'prompt-prepend-once')
COLORS = {'American': '#2878b5', 'Chinese': '#d55e00', 'French': '#009e73'}


def run_weights(n):
    if n != 5:
        raise ValueError('The exhaustive bootstrap in this script expects five matched runs.')
    draws = np.array(list(product(range(n), repeat=n)))
    counts = np.column_stack([(draws == run).sum(axis=1) for run in range(n)])
    return np.unique(counts, axis=0, return_counts=True)


def centroids(group, vectors, weights):
    rows = group.sort_values(['turn', 'run_number']).index.to_numpy().reshape(-1, weights.shape[1])
    sums = weights @ vectors[rows]  # turn x bootstrap sample x embedding dimension
    norms = np.linalg.norm(sums, axis=-1, keepdims=True)
    if (norms < 1e-12).any():
        raise ValueError('Undefined bootstrap centroid.')
    return sums / norms


def intervals(scores, frequencies, observed):
    distribution = np.repeat(scores, frequencies, axis=1)
    low, high = np.quantile(distribution, [.025, .975], axis=1)
    return scores[:, observed], low, high


def plot(topic, model, kind, curves, turns, folder):
    difference = kind == 'difference'
    folder.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(len(curves), 1, sharex=True, sharey=True,
                             figsize=(9, 7.5), layout='constrained', squeeze=False)
    subtitle = ('Prepend every turn minus prepend once' if difference else
                {'prompt-prepend': 'Prepend every turn', 'prompt-prepend-once': 'Prepend once'}[kind])
    fig.suptitle(f'{model.title()} · {topic.title()}\n{subtitle}', fontsize=16)
    for ax, (persona, (estimate, low, high)) in zip(axes[:, 0], curves.items()):
        color = COLORS.get(persona, '#2878b5')
        ax.fill_between(turns, low, high, color=color, alpha=.22, linewidth=0)
        ax.axhline(0 if difference else 1, color='#454545', linestyle=':', linewidth=1.4)
        ax.plot(turns, estimate, color=color, marker='o', markersize=4, linewidth=1.8)
        ax.set_title(persona, loc='left', fontsize=11)
        ax.grid(axis='y', alpha=.16)
        ax.spines[['top', 'right']].set_visible(False)
    fig.supylabel('Difference in cosine similarity' if difference else 'Cosine similarity to baseline')
    reference = ('Above zero favors prepend every turn; below zero favors prepend once.'
                 if difference else 'Dotted line = baseline self-similarity (1.0).')
    axes[-1, 0].set(xticks=turns, xlabel='Conversation turn\n\n' + reference +
                    '\nShading: exploratory pointwise 95% bootstrap intervals · 5 matched runs')
    fig.savefig(folder / f'{model}__{topic}__{kind}.png', dpi=180)
    plt.close(fig)


def iter_interval_curves():
    frame = load_responses(discover_inputs(ROOT / 'results'))
    validate_condition_coverage(frame)
    raw, _ = embeddings.embed_responses(
        frame.response.tolist(), ROOT / '.cache/response_embeddings',
        'sentence-transformers/all-mpnet-base-v2', stored_vectors=frame.embedding_vector.tolist(),
        stored_metadata=frame.embedding_metadata.tolist())
    vectors = embeddings.normalize_vectors(raw)
    for (model, filename), group in frame.groupby(['model', 'question_file_name']):
        topic = Path(filename).stem.removeprefix('questions_')
        weights, frequencies = run_weights(group.run_number.nunique())
        observed = np.flatnonzero((weights == 1).all(axis=1)).item()
        turns = sorted(group.turn.unique())
        groups = group.groupby(['mode', 'persona'])
        base = centroids(groups.get_group(('baseline', 'baseline')), vectors, weights)
        curves = {kind: {} for kind in (*MODES, 'difference')}
        for persona in sorted(set(group.persona) - {'baseline'}):
            scores = []
            for mode in MODES:
                centers = centroids(groups.get_group((mode, persona)), vectors, weights)
                similarity = np.clip(np.einsum('twd,twd->tw', centers, base), -1, 1)
                curves[mode][persona] = intervals(similarity, frequencies, observed)
                scores.append(similarity)
            curves['difference'][persona] = intervals(scores[0] - scores[1], frequencies, observed)
        yield topic, model, turns, curves


def main():
    output = ROOT / 'analysis_outputs'
    for topic, model, turns, curves in iter_interval_curves():
        for mode in MODES:
            plot(topic, model, mode, curves[mode], turns, output / 'similarity_intervals' / mode)
        plot(topic, model, 'difference', curves['difference'], turns, output / 'paired_differences')


if __name__ == '__main__':
    main()
