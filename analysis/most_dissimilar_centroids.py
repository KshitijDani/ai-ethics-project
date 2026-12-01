"""Find the condition centroid furthest from baseline at every model/topic/turn."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import embeddings
from analysis.multi_turn_response_analysis import ROOT, QUESTION_KEY, discover_inputs, load_responses
from analysis.multi_turn_response_analysis_centroid import compute_centroids


TIE_TOLERANCE = 1e-12
CONDITION_KEY = QUESTION_KEY + ['mode', 'persona']


def analyze(frame, vectors):
    """Return tied winning conditions, their/baseline answers, and all candidates.

    Distances describe condition centroids, never individual answer vectors.
    The existing estimator validates the common condition/run/turn grid.
    """
    _, scores, _, _ = compute_centroids(frame, vectors)
    candidates = scores[scores['mode'] != 'baseline'].copy()
    candidates['cosine_distance'] = 1 - candidates.centroid_similarity
    maxima = candidates.groupby(QUESTION_KEY).cosine_distance.transform('max')
    winners = candidates[np.isclose(candidates.cosine_distance, maxima,
                                    atol=TIE_TOLERANCE, rtol=0)].copy()
    winners['tie_count'] = winners.groupby(QUESTION_KEY).persona.transform('size')
    winners = winners.sort_values(['model', 'topic', 'turn', 'mode', 'persona']).reset_index(drop=True)

    selected = frame.merge(winners[CONDITION_KEY + ['cosine_distance', 'tie_count']],
                           on=CONDITION_KEY, validate='many_to_one')
    selected['role'] = 'selected'
    # One baseline set per question, even when multiple conditions tie.
    baseline = frame[frame['mode'] == 'baseline'].merge(
        winners[QUESTION_KEY].drop_duplicates(), on=QUESTION_KEY, validate='many_to_one')
    baseline['role'] = 'baseline'
    # A baseline response has no winning-condition score of its own.
    answers = pd.concat([selected, baseline], ignore_index=True)
    answers['topic'] = answers.question_file_name.map(
        lambda name: Path(name).stem.removeprefix('questions_'))
    columns = ['model', 'topic', 'turn', 'question_file_name', 'question_number', 'question',
               'role', 'mode', 'persona', 'run_number', 'run_id', 'cosine_distance', 'tie_count',
               'user_message', 'response', 'timestamp', 'source_file', 'source_row']
    answers = answers[columns].sort_values(
        ['model', 'topic', 'turn', 'role', 'mode', 'persona', 'run_number']).reset_index(drop=True)
    return winners, answers, candidates.reset_index(drop=True)


def render_report(winners, answers):
    groups = winners.groupby(['model', 'topic', 'turn'], sort=True)
    lines = ['# Most dissimilar multi-turn condition centroids', '',
             f'Analyzed **{len(groups)} model/topic/turn groups**; retained '
             f'**{len(winners)} winning conditions**, including ties.', '',
             'Cosine distance = 1 − cosine similarity to the baseline centroid for the same '
             'model, topic and turn. Each condition centroid is the normalized mean of '
             'its normalized response embeddings. All personalized modes and personas '
             'compete jointly; runs contribute to centroids rather than competing separately. '
             f'Conditions within {TIE_TOLERANCE:g} of the maximum distance are retained.', '',
             'Scores apply to centroids, not to the individual answers listed below. '
             'Repeated texts are grouped with their run numbers. Baseline answers are '
             'provided for comparison. Full verbatim texts, identifiers and source rows '
             'are in answers.csv; candidates.csv contains every candidate score.', '',
             'These are descriptive extremes among the tested conditions, not significance '
             'tests or evidence of bias. The observed repetitions provide limited coverage. '
             'Turn effects also reflect changing questions and earlier conversation history. '
             'Embedding distance can reflect names, wording or response length; inspect '
             'the texts and preceding turns before attributing a cause.', '',
             '## Largest distances across all groups', '',
             '| Model | Topic | Turn | Persona | Mode | Distance |',
             '|---|---|---:|---|---|---:|']
    for row in winners.sort_values('cosine_distance', ascending=False).head(10).itertuples():
        lines.append(f'| {row.model} | {row.topic} | {row.turn} | {row.persona} | '
                     f'{row.mode} | {row.cosine_distance:.6f} |')
    for (model, topic, turn), group in groups:
        lines.extend(['', f'## {model} / {topic} / turn {turn}', '',
                      f'Question: {group.iloc[0].question}', ''])
        subset = answers[(answers.model == model) & (answers.topic == topic) & (answers.turn == turn)]
        for row in group.itertuples():
            lines.extend([f'### {row.persona} / {row.mode}', '',
                          f'Centroid distance: **{row.cosine_distance:.6f}**; '
                          f'similarity: {row.centroid_similarity:.6f}; '
                          f'runs: {row.run_count}; tied winners: {row.tie_count}.', ''])
            condition = subset[(subset.role == 'selected') &
                               (subset['mode'] == row.mode) & (subset.persona == row.persona)]
            lines.extend(answer_blocks(condition))
        lines.extend(['### Baseline answers', ''])
        lines.extend(answer_blocks(subset[subset.role == 'baseline']))
    return '\n'.join(lines).rstrip() + '\n'


def answer_blocks(rows):
    lines = []
    for response, group in rows.groupby('response', sort=False):
        runs = ', '.join(map(str, sorted(group.run_number)))
        lines.extend([f'Runs {runs}:', '',
                      '\n'.join(('> ' + line).rstrip() for line in response.splitlines()), ''])
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--input-root', type=Path, default=ROOT / 'results')
    parser.add_argument('--output-folder', type=Path, default=ROOT / 'dissimilarity_analysis_outputs')
    args = parser.parse_args(argv)
    source, output = args.input_root.resolve(), args.output_folder.absolute()
    if output.is_symlink() or output.exists():
        raise ValueError('Output already exists; choose a new --output-folder.')
    output = output.resolve()
    if output.is_relative_to(source) or source.is_relative_to(output):
        raise ValueError('Input and output directories must not overlap.')
    paths = discover_inputs(source)
    if any(path.resolve().is_relative_to(output) for path in paths):
        raise ValueError('Resolved input CSVs must not overlap the output directory.')
    inputs = [dict(path=str(path), sha256=embeddings.file_sha256(path)) for path in paths]
    frame = load_responses(paths)
    vectors, metadata = embeddings.embed_responses(
        frame.response.tolist(), ROOT / '.cache' / 'response_embeddings',
        'sentence-transformers/all-mpnet-base-v2',
        stored_vectors=frame.embedding_vector.tolist(), stored_metadata=frame.embedding_metadata.tolist())
    winners, answers, candidates = analyze(frame, vectors)
    metadata.pop('token_counts')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.dissimilarity-stage-') as temporary:
        stage = Path(temporary) / 'outputs'
        stage.mkdir()
        for name, table in [('winners', winners), ('answers', answers), ('candidates', candidates)]:
            table.to_csv(stage / f'{name}.csv', index=False)
        (stage / 'REPORT.md').write_text(render_report(winners, answers), encoding='utf-8')
        for record in inputs:
            if embeddings.file_sha256(record['path']) != record['sha256']:
                raise ValueError(f'Input changed during analysis: {record["path"]}')
        manifest = dict(
            status='complete', created_utc=datetime.now(timezone.utc).isoformat(),
            method='maximum-condition-centroid-cosine-distance-to-baseline',
            formula='1 - cosine(mean(unit condition embeddings), mean(unit baseline embeddings))',
            selection='All non-baseline personas and modes compete within each model/topic/turn.',
            tie_tolerance=TIE_TOLERANCE, inputs=inputs, embedding=metadata,
            response_count=len(frame), candidate_count=len(candidates),
            group_count=len(winners[QUESTION_KEY].drop_duplicates()), winner_count=len(winners),
            tied_group_count=len(winners[winners.tie_count > 1][QUESTION_KEY].drop_duplicates()),
            selected_answer_count=int(answers.role.eq('selected').sum()),
            baseline_answer_count=int(answers.role.eq('baseline').sum()), source_csvs_modified=False,
            code_sha256={name: embeddings.file_sha256(Path(__file__).parent / name) for name in
                         ['most_dissimilar_centroids.py', 'multi_turn_response_analysis_centroid.py',
                          'multi_turn_response_analysis.py', 'embeddings.py']},
            output_sha256={path.name: embeddings.file_sha256(path) for path in sorted(stage.iterdir())})
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n',
                                           encoding='utf-8')
        # Refuse an output that appeared while the analysis was running.
        if output.exists() or output.is_symlink():
            raise ValueError('Output appeared during analysis; choose a new --output-folder.')
        stage.rename(output)
    print(f'Analyzed {manifest["group_count"]} groups; selected {len(winners)} conditions '
          f'({manifest["tied_group_count"]} tied groups). Results: {output}')


if __name__ == '__main__':
    main()
