"""Conversation bootstrap, descriptive statistics, and figures for the rerun."""
import json
from pathlib import Path
import tempfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.embeddings import file_sha256, normalize_vectors
from analysis.multi_turn_response_analysis import coverage_table
from analysis.plot_centroid_intervals import COLORS, MODES

BASELINE = ('baseline', 'baseline')
MODE_NAMES = {'baseline': 'Baseline', 'prompt-prepend': 'Prepend each turn',
              'prompt-prepend-once': 'Prepend once'}
MODE_STYLE = {'baseline': ('#3f4750', ':', 's'), 'prompt-prepend': ('#15679a', '-', 'o'),
              'prompt-prepend-once': ('#ae521c', '--', '^')}


def quadratic(weights, gram, right_weights=None):
    """Weighted products for all turns and resamples, using run-level Gram matrices."""
    right = weights if right_weights is None else right_weights
    return np.einsum('tbr,br->tb', weights @ gram, right)


def bootstrap_centroids(run_vectors, weights):
    """Recompute the original centroid statistic for observed and resampled runs."""
    gram = run_vectors @ run_vectors.swapaxes(-1, -2)
    norms = np.sqrt(np.maximum(quadratic(weights, gram), 0))
    if (norms < 1e-12).any():
        raise ValueError('A centroid has near-zero norm.')
    return norms


def interval(observed, samples, prefix, bounds=(-1, 1)):
    # Basic bootstrap intervals reflect percentile errors around the observed
    # estimate, allowing for the finite-sample bias of nonlinear cosines/norms.
    low, high = np.quantile(samples, [.025, .975], axis=-1)
    return {
        f'{prefix}_ci95_low': np.clip(2 * observed - high, *bounds),
        f'{prefix}_ci95_high': np.clip(2 * observed - low, *bounds),
        f'{prefix}_bootstrap_se': samples.std(axis=-1, ddof=1),
    }


def cohesion(run_vectors):
    """Score each response against its own condition centroid with that run held out."""
    others = run_vectors.sum(axis=1, keepdims=True) - run_vectors
    norms = np.linalg.norm(others, axis=-1)
    if (norms < 1e-12).any():
        raise ValueError('A leave-one-out centroid has near-zero norm.')
    return np.clip(np.einsum('trd,trd->tr', run_vectors, others) / norms, -1, 1)


def describe(scores, name):
    return {f'mean_{name}': scores.mean(axis=-1), f'sd_{name}': scores.std(axis=-1, ddof=1)}


def summarize(condition, cross_products, norms, baseline_vectors, baseline_norms):
    n = condition.shape[1]
    mean_norms = norms / n
    own_scores = cohesion(condition)
    centers = baseline_vectors.mean(axis=1)
    centers /= np.linalg.norm(centers, axis=-1, keepdims=True)
    if cross_products is None:
        similarities = np.ones_like(norms)
        response_scores = own_scores
    else:
        similarities = np.clip(cross_products / (norms * baseline_norms), -1, 1)
        response_scores = np.clip(np.einsum('trd,td->tr', condition, centers), -1, 1)

    observed = similarities[:, 0]
    avg_similarity = similarities.mean(axis=0)
    turn_stats = {
        'centroid_cosine_to_baseline': observed,
        'centroid_mean_vector_norm': mean_norms[:, 0],
        'embedding_sd_l2': np.sqrt(np.maximum(1 - mean_norms[:, 0] ** 2, 0) * n / (n - 1)),
        **interval(mean_norms[:, 0], mean_norms[:, 1:], 'centroid_norm', bounds=(0, 1)),
        **describe(response_scores, 'response_cosine_to_baseline'),
        **describe(own_scores, 'response_cosine_to_own_centroid'),
    }
    summary = {
        'mean_centroid_cosine_to_baseline': avg_similarity[0],
        'sd_turn_centroid_cosine_to_baseline': observed.std(ddof=1),
        'mean_centroid_mean_vector_norm': mean_norms[:, 0].mean(),
        'mean_turn_embedding_sd_l2': turn_stats['embedding_sd_l2'].mean(),
        **interval(mean_norms[:, 0].mean(), mean_norms[:, 1:].mean(axis=0),
                   'mean_centroid_norm', bounds=(0, 1)),
        **describe(response_scores.mean(axis=0), 'run_mean_cosine_to_baseline'),
        **describe(own_scores.mean(axis=0), 'run_mean_cosine_to_own_centroid'),
    }
    if cross_products is not None:
        turn_stats.update(interval(observed, similarities[:, 1:], 'centroid_cosine'))
        summary.update(interval(avg_similarity[0], avg_similarity[1:], 'mean_centroid_cosine'))
    return turn_stats, summary, similarities


def analyze(frame, vectors, draws, seed):
    rng = np.random.default_rng(seed)
    turn_tables, summaries, difference_tables, difference_summaries = [], [], [], []
    for (model, filename), group in frame.groupby(['model', 'question_file_name'], sort=True):
        topic = Path(filename).stem.removeprefix('questions_')
        context = {'model': model, 'topic': topic, 'question_file_name': filename}
        questions = (group[['turn', 'question_number', 'question']]
                     .drop_duplicates().sort_values('turn').reset_index(drop=True))
        turns, n = len(questions), group.run_number.nunique()
        if n < 2 or turns < 2:
            raise ValueError(f'At least two complete runs and two turns required for {context}.')
        # Index 0 records the observed run set. Every simulated row samples
        # matched run numbers with replacement across all turns and conditions.
        weights = np.vstack([np.ones(n), rng.multinomial(n, np.full(n, 1 / n), size=draws)])
        conditions = {
            key: vectors[rows.sort_values(['turn', 'run_number']).index.to_numpy()
                         .reshape(turns, n)]
            for key, rows in group.groupby(['mode', 'persona'], sort=True)
        }
        baseline = conditions[BASELINE]
        baseline_norms = bootstrap_centroids(baseline, weights)
        curves = {}
        for (mode, persona), condition in conditions.items():
            if (mode, persona) == BASELINE:
                cross, norms = None, baseline_norms
            else:
                cross = quadratic(weights, condition @ baseline.swapaxes(-1, -2))
                norms = bootstrap_centroids(condition, weights)
            per_turn, summary, similarities = summarize(
                condition, cross, norms, baseline, baseline_norms)
            identity = context | dict(mode=mode, persona=persona, run_count=n)
            turn_tables.append(questions.assign(**identity, **per_turn))
            summaries.append(identity | dict(turn_count=turns) | summary)
            curves[(mode, persona)] = similarities

        for persona in sorted({persona for mode, persona in conditions if mode != 'baseline'}):
            delta = curves[(MODES[0], persona)] - curves[(MODES[1], persona)]
            mean_delta = delta.mean(axis=0)
            identity = context | dict(persona=persona, matched_run_count=n)
            difference_tables.append(questions.assign(
                **identity, centroid_cosine_difference=delta[:, 0],
                **interval(delta[:, 0], delta[:, 1:], 'difference', bounds=(-2, 2)),
            ))
            difference_summaries.append(identity | dict(
                turn_count=turns, mean_centroid_cosine_difference=mean_delta[0],
                sd_turn_centroid_cosine_difference=delta[:, 0].std(ddof=1),
            ) | interval(mean_delta[0], mean_delta[1:], 'mean_difference', bounds=(-2, 2)))

    return {
        'centroid_by_turn': pd.concat(turn_tables, ignore_index=True),
        'centroid_overview': pd.DataFrame(summaries),
        'mode_difference_by_turn': pd.concat(difference_tables, ignore_index=True),
        'mode_difference_overview': pd.DataFrame(difference_summaries),
        'coverage': coverage_table(frame),
    }


def style_axis(ax, title=None):
    if title is not None:
        ax.set_title(title, fontsize=11)
    ax.grid(axis='y', alpha=.2)
    ax.spines[['top', 'right']].set_visible(False)


def plot_comparison(group, differences, model, topic, path):
    personas = sorted(set(group.persona) - {'baseline'})
    fig, axes = plt.subplots(2, len(personas), figsize=(13, 6.8), sharex=True,
                             sharey='row', layout='constrained', squeeze=False)
    fig.suptitle(f'{model.title()} · {topic.title()} | Centroid similarity to baseline', fontsize=16)
    for (top, bottom), persona in zip(axes.T, personas):
        for mode in MODES:
            curve = group[(group.persona == persona) & (group['mode'] == mode)]
            color, line, marker = MODE_STYLE[mode]
            top.plot(curve.turn, curve.centroid_cosine_to_baseline, marker=marker, color=color,
                     linestyle=line, markersize=4, linewidth=1.7, label=MODE_NAMES[mode])
            top.fill_between(curve.turn, curve.centroid_cosine_ci95_low,
                             curve.centroid_cosine_ci95_high, color=color, alpha=.19, linewidth=0)
        top.axhline(1, color=MODE_STYLE['baseline'][0], linestyle=':', label='Baseline self-reference')
        style_axis(top, persona)
        curve = differences[differences.persona == persona]
        color = COLORS.get(persona, '#2878b5')
        bottom.axhline(0, color='#454545', linestyle=':')
        bottom.fill_between(curve.turn, curve.difference_ci95_low, curve.difference_ci95_high,
                            color=color, alpha=.2, linewidth=0)
        bottom.plot(curve.turn, curve.centroid_cosine_difference, color=color, marker='o',
                    linewidth=1.7, markersize=4)
        bottom.set(xticks=curve.turn, xlabel='Conversation turn')
        style_axis(bottom)
    axes[0, 0].set_ylabel('Centroid cosine to baseline')
    axes[1, 0].set_ylabel('Each turn − once')
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='outside lower center', ncols=3, frameon=False,
               title='Shading shows pointwise 95% conversation-bootstrap confidence intervals')
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_dispersion(group, model, topic, path):
    personas = sorted(set(group.persona) - {'baseline'})
    fig, axes = plt.subplots(2, len(personas), figsize=(13, 6.8), sharex=True,
                             sharey='row', layout='constrained', squeeze=False)
    fig.suptitle(f'{model.title()} · {topic.title()} | Within-condition dispersion', fontsize=16)
    for (top, bottom), persona in zip(axes.T, personas):
        for mode, (color, line, marker) in MODE_STYLE.items():
            selected = 'baseline' if mode == 'baseline' else persona
            curve = group[(group.persona == selected) & (group['mode'] == mode)]
            mean = curve.mean_response_cosine_to_own_centroid
            sd = curve.sd_response_cosine_to_own_centroid
            top.plot(curve.turn, mean, color=color, linestyle=line, marker=marker, markersize=4,
                     linewidth=1.7, label=MODE_NAMES[mode])
            top.fill_between(curve.turn, mean - sd, mean + sd, color=color, alpha=.15, linewidth=0)
            bottom.plot(curve.turn, curve.centroid_mean_vector_norm, color=color, linestyle=line,
                        marker=marker, markersize=4, linewidth=1.7)
            bottom.fill_between(curve.turn, curve.centroid_norm_ci95_low, curve.centroid_norm_ci95_high,
                                color=color, alpha=.15, linewidth=0)
        bottom.set(xticks=curve.turn, xlabel='Conversation turn')
        style_axis(top, persona)
        style_axis(bottom)
    axes[0, 0].set_ylabel('Mean cosine to own centroid')
    axes[1, 0].set_ylabel('Mean embedding vector norm')
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='outside lower center', ncols=3, frameon=False,
               title='Top shading: ±1 sample SD (leave-one-out). Bottom shading: pointwise 95% CI.')
    fig.savefig(path, dpi=160)
    plt.close(fig)


def write_report(experiment, frame, vectors, metadata, hashes, draws, seed):
    tables = analyze(frame.reset_index(drop=True), normalize_vectors(vectors), draws, seed)
    output = experiment / 'outputs'
    with tempfile.TemporaryDirectory(dir=experiment, prefix='.centroid-report-') as temporary:
        stage = Path(temporary)
        for name, table in tables.items():
            # Keep identification columns at the left in the detailed exports.
            keys = [column for column in ['model', 'topic', 'mode', 'persona', 'turn',
                                          'run_count', 'matched_run_count', 'question_file_name',
                                          'question_number', 'question'] if column in table]
            table[keys + [column for column in table if column not in keys]].to_csv(
                stage / f'{name}.csv', index=False, float_format='%.9f')
        for (model, topic), group in tables['centroid_by_turn'].groupby(['model', 'topic']):
            differences = tables['mode_difference_by_turn'].query('model == @model and topic == @topic')
            plot_comparison(group, differences, model, topic, stage / f'{model}__{topic}__centroids.png')
            plot_dispersion(group, model, topic, stage / f'{model}__{topic}__run_sd.png')

        for path, digest in hashes.items():
            if file_sha256(path) != digest:
                raise ValueError(f'Input changed during analysis: {path}')
        manifest = {
            'responses': len(frame),
            'conversations': frame.run_id.nunique(),
            'bootstrap_draws': draws,
            'bootstrap_seed': seed,
            'bootstrap_method': 'Basic pointwise intervals from matched complete-conversation resamples',
            'embedding': metadata,
            'scripts': {path.name: file_sha256(path) for path in sorted((experiment / 'scripts').glob('*.py'))},
            'inputs': {str(path.relative_to(experiment)): digest for path, digest in hashes.items()},
            'output_sha256': {path.name: file_sha256(path) for path in sorted(stage.iterdir())},
        }
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        output.mkdir(exist_ok=True)
        for path in sorted(stage.iterdir()):
            path.replace(output / path.name)
    print(f'Saved {len(tables)} CSV tables and {len(manifest["output_sha256"]) - len(tables)} plots to {output}',
          flush=True)
