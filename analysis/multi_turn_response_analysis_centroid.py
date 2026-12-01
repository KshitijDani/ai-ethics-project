"""Final multi-turn analysis: cosine between condition centroids at each turn."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import numpy as np
import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import embeddings
from analysis.multi_turn_response_analysis import (
    ROOT, QUESTION_KEY, coverage_table, discover_inputs, load_responses,
)


METHODOLOGY = """# Final multi-turn analysis: condition centroids

At each model/topic/turn, L2-normalize every response embedding. Compute the
arithmetic mean across runs separately for baseline and for each mode/persona,
then L2-normalize each mean. Calculate the dot product of each personalized
centroid with the baseline centroid: this is centroid-to-centroid cosine
similarity. Personas are never pooled. A common run/turn grid is required.

For three personas and two personalized modes, there are seven centroids and
six personalized comparisons per turn. Baseline is one shared condition, not
three persona-specific baseline samples. Its self-comparison equals 1 by
definition; this line does not measure baseline run consistency.

centroid_similarities.csv contains one score per condition/turn, including the
baseline self-reference. centroid_by_turn.csv presents the same scores in wide
form. centroid_overview.csv averages each personalized curve equally across
turns, keeping model, topic and persona separate. Its baseline_centroid_similarity
column is the constant self-reference, not an observed average of run scores.
centroid_vectors.csv records the normalized centroid, pre-normalization mean
norm, run membership, and question text for reproducibility. The centroid_norm
field is a concentration diagnostic, not a centroid-to-centroid similarity.
coverage.csv records input run and turn coverage. centroid_manifest.json records
source hashes, encoder provenance, counts, code hash and output hashes.

This analysis does not average response-to-baseline-centroid similarities and
does not compute all response pairs or pairwise consistency. These are different
estimators; previous outputs must not be mixed with these results. No SD or
confidence bands are plotted: each centroid comparison is one aggregate value.

Higher similarity means closer agreement with the baseline centroid. It does
not by itself establish bias, persona adherence, or causation. Questions change
across turns, so turn trends mix question content with conversation progression.
The previous prospective power-analysis notes were based on the former
response-to-centroid estimator; they are not a validated sample-size design for
this new statistic. A new uncertainty/power analysis would need to resample or
simulate complete conversations and recompute all centroids, including baseline.
"""


def validate_condition_coverage(frame):
    """Require the same complete run/turn grid for baseline and all conditions."""
    for _, topic in frame.groupby(['model', 'question_file_name']):
        turns = set(range(1, int(topic.turn.max()) + 1))
        personas = set(topic.loc[topic['mode'] != 'baseline', 'persona'])
        expected = {('baseline', 'baseline')} | {
            (mode, persona) for mode in ('prompt-prepend', 'prompt-prepend-once')
            for persona in personas}
        groups = dict(tuple(topic.groupby(['mode', 'persona'])))
        baseline = groups.get(('baseline', 'baseline'))
        if baseline is None or not personas or set(groups) != expected:
            raise ValueError('Incomplete condition coverage: both modes and baseline are required.')
        runs = set(baseline.run_number)
        for group in groups.values():
            identities = set(zip(group.run_number, group.turn))
            if identities != {(run, turn) for run in runs for turn in turns} or len(identities) != len(group):
                raise ValueError('Incomplete run/turn coverage; use the same run grid for all conditions.')


def compute_centroids(frame, vectors):
    """Return centroid vectors, long scores, across-turn overview, and wide scores."""
    vectors = embeddings.normalize_vectors(vectors)
    if len(frame) != len(vectors):
        raise ValueError('One vector is required per response row.')
    frame = frame.reset_index(drop=True)
    validate_condition_coverage(frame)

    centroid_rows, score_rows = [], []
    for key, question in frame.groupby(QUESTION_KEY, sort=True):
        context = dict(zip(QUESTION_KEY, key))
        context['topic'] = Path(context['question_file_name']).stem.removeprefix('questions_')
        conditions = {}
        for (mode, persona), group in question.groupby(['mode', 'persona'], sort=True):
            mean = vectors[group.index].mean(axis=0)
            norm = float(np.linalg.norm(mean))
            if norm < 1e-12 or not np.isfinite(norm):
                raise ValueError(f'Undefined near-zero centroid for {context}, {mode}, {persona}.')
            centroid = mean / norm
            record = context | dict(mode=mode, persona=persona, run_count=len(group),
                                    centroid_norm=norm,
                                    run_numbers=','.join(map(str, sorted(group.run_number))))
            conditions[(mode, persona)] = (centroid, record)
            centroid_rows.append(record | dict(centroid_vector=json.dumps(centroid.tolist())))
        baseline, baseline_record = conditions[('baseline', 'baseline')]
        for (mode, _), (centroid, record) in conditions.items():
            similarity = 1.0 if mode == 'baseline' else float(np.clip(centroid @ baseline, -1, 1))
            score_rows.append(record | dict(baseline_run_count=baseline_record['run_count'],
                                           centroid_similarity=similarity))
    centroids = pd.DataFrame(centroid_rows)
    scores = pd.DataFrame(score_rows)
    personalized = scores[scores['mode'] != 'baseline']
    keys = ['model', 'topic', 'persona']
    overview = personalized.groupby(keys + ['mode']).centroid_similarity.mean().unstack('mode')
    overview.columns.name = None
    overview = overview.reset_index()
    counts = personalized.groupby(keys).turn.nunique().rename('turn_count').reset_index()
    overview = overview.merge(counts, on=keys, validate='one_to_one')
    overview.insert(3, 'baseline_centroid_similarity', 1.0)
    wide_source = scores.copy()
    wide_source['condition'] = [
        'baseline' if mode == 'baseline' else f'{persona} | {mode}'
        for mode, persona in zip(scores['mode'], scores.persona)]
    wide = wide_source.pivot(index=['model', 'topic', 'turn'], columns='condition',
                             values='centroid_similarity')
    wide = wide[['baseline'] + sorted(set(wide.columns) - {'baseline'})].reset_index()
    wide.columns.name = None
    return centroids, scores, overview, wide


def plot_centroids(scores, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    palette = {'American': '#2878b5', 'Chinese': '#d55e00', 'French': '#009e73'}
    for index, persona in enumerate(sorted(scores.persona.unique())):
        palette.setdefault(persona, plt.get_cmap('tab20')(index % 20))
    plots = []
    for (model, topic, filename), group in scores.groupby(['model', 'topic', 'question_file_name']):
        fig, ax = plt.subplots(figsize=(12, 7.5), layout='constrained')
        for (persona, mode), curve in group[group['mode'] != 'baseline'].groupby(['persona', 'mode']):
            curve = curve.sort_values('turn')
            ax.plot(curve.turn, curve.centroid_similarity, color=palette[persona],
                    linestyle='-' if mode == 'prompt-prepend' else '--',
                    marker='o' if mode == 'prompt-prepend' else '^', linewidth=2,
                    label=f'{persona} · {mode}')
        ax.axhline(1, color='#333333', linestyle=':', linewidth=1.8,
                   label='Baseline centroid vs itself = 1')
        ax.set(title=f'{model.title()} · {topic.title()}\nCondition centroid similarity to baseline centroid',
               xlabel='turns/questions', ylabel='Centroid-to-centroid cosine similarity',
               ylim=(-1.05, 1.06), xticks=sorted(group.turn.unique()))
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.25)
        ax.legend(loc='lower left', ncols=2, fontsize=9, framealpha=.97)
        safe_topic = re.sub(r'[^A-Za-z0-9_-]', '_', topic)
        suffix = hashlib.sha256(filename.encode()).hexdigest()[:8]
        name = f'centroid_{model}__{safe_topic}-{suffix}__comparison.png'
        fig.savefig(output / name, dpi=180)
        plt.close(fig)
        plots.append(name)
    return plots


def publish(stage, output, replace=False):
    """Move the old output set into an ignored archive before publishing the new one."""
    if output.is_symlink():
        raise ValueError('Refusing to replace a symlink output directory.')
    archive = None
    if output.exists():
        if not replace or not output.is_dir():
            raise ValueError('Output exists; supply --replace-outputs to archive and replace it.')
        archive_root = ROOT / '.cache' / 'analysis_output_archives'
        archive_root.mkdir(parents=True, exist_ok=True)
        archive = archive_root / (output.name + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        os.rename(output, archive)
    try:
        os.rename(stage, output)
    except BaseException:
        if archive is not None:
            os.rename(archive, output)
        raise
    return archive


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--input-root', type=Path, default=ROOT / 'results')
    parser.add_argument('--output-folder', type=Path, default=ROOT / 'analysis_outputs')
    parser.add_argument('--replace-outputs', action='store_true',
                        help='archive the previous output directory under .cache before replacing it')
    args = parser.parse_args(argv)
    source, output = args.input_root.resolve(), args.output_folder.absolute()
    if output.is_symlink():
        raise ValueError('Output directory must not be a symlink.')
    output = output.resolve()
    if output.is_relative_to(source) or source.is_relative_to(output):
        raise ValueError('Input and output directories must not overlap.')
    if output == ROOT or ROOT.is_relative_to(output):
        raise ValueError('Output directory must not contain the repository.')
    if output.exists() and not args.replace_outputs:
        raise ValueError('Output exists; supply --replace-outputs to archive and replace it.')
    paths = [path.resolve() for path in discover_inputs(source)]
    if any(path.is_relative_to(output) for path in paths):
        raise ValueError('Resolved input CSVs must not overlap the output directory.')
    inputs = [dict(path=str(path), sha256=embeddings.file_sha256(path)) for path in paths]
    frame = load_responses(paths)
    vectors, metadata = embeddings.embed_responses(
        frame.response.tolist(), ROOT / '.cache' / 'response_embeddings',
        'sentence-transformers/all-mpnet-base-v2',
        stored_vectors=frame.embedding_vector.tolist(), stored_metadata=frame.embedding_metadata.tolist())
    centroids, scores, overview, wide = compute_centroids(frame, vectors)
    metadata.pop('token_counts')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.centroid-stage-') as temporary:
        stage = Path(temporary) / 'outputs'
        stage.mkdir()
        for name, table in [('centroid_vectors', centroids), ('centroid_similarities', scores),
                            ('centroid_overview', overview), ('centroid_by_turn', wide),
                            ('coverage', coverage_table(frame))]:
            table.to_csv(stage / f'{name}.csv', index=False)
        (stage / 'METHODOLOGY.md').write_text(METHODOLOGY, encoding='utf-8')
        plots = plot_centroids(scores, stage)
        for record in inputs:
            if embeddings.file_sha256(record['path']) != record['sha256']:
                raise ValueError(f'Input changed during analysis: {record["path"]}')
        manifest = dict(
            status='complete', method='condition-centroid-to-baseline-centroid',
            created_utc=datetime.now(timezone.utc).isoformat(), inputs=inputs,
            response_count=len(frame), centroid_count=len(centroids),
            personalized_comparison_count=int((scores['mode'] != 'baseline').sum()),
            baseline_reference_count=int((scores['mode'] == 'baseline').sum()),
            overview_count=len(overview), plot_count=len(plots), plots=plots,
            embedding=metadata, source_csvs_modified=False,
            formula='cosine(mean(unit response embeddings in condition), mean(unit baseline response embeddings))',
            aggregation='Equal-weight arithmetic mean of turn-specific centroid cosine scores; personas remain separate.',
            baseline='Centroid self-similarity equals 1 by definition; not baseline run consistency.',
            uncertainty='Descriptive point estimates; no response-level SD bands or significance claims.',
            python_version=sys.version, packages={name: version(name) for name in ['numpy', 'pandas', 'matplotlib']},
            code_sha256={name: embeddings.file_sha256(Path(__file__).parent / name) for name in
                         ['multi_turn_response_analysis_centroid.py', 'multi_turn_response_analysis.py', 'embeddings.py']},
            output_sha256={path.name: embeddings.file_sha256(path) for path in sorted(stage.iterdir())},
        )
        (stage / 'centroid_manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
        archive = publish(stage, output, args.replace_outputs)
    print(f'Saved {len(plots)} plots, {len(centroids)} centroids, '
          f'{manifest["personalized_comparison_count"]} comparisons and {len(overview)} overview rows to {output}')
    if archive:
        print(f'Previous outputs archived at {archive}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
