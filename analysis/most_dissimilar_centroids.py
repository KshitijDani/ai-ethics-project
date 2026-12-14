"""Find one individual answer furthest from baseline per topic/question across all models."""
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
from analysis.multi_turn_response_analysis_centroid import validate_condition_coverage


SELECTION_KEY = [column for column in QUESTION_KEY if column != 'model']


RESPONSE_COLUMNS = ['model', 'topic', 'turn', 'question_file_name', 'question_number', 'question',
                    'mode', 'persona', 'run_number', 'run_id', 'cosine_similarity',
                    'cosine_distance', 'baseline_run_count', 'user_message', 'response',
                    'timestamp', 'source_file', 'source_row']


def analyze(frame, vectors):
    """Return one overall furthest answer per question, comparison answers and candidates.

    All non-baseline response vectors compete individually across models, personas,
    modes and runs. Exact ties choose model, mode, persona, run number, then run ID
    in ascending order. The existing estimator validates complete coverage.
    """
    frame = frame.reset_index(drop=True)
    vectors = embeddings.normalize_vectors(vectors)
    if len(frame) != len(vectors):
        raise ValueError('One vector is required per response row.')
    validate_condition_coverage(frame)
    question_sets = [set(group[SELECTION_KEY].itertuples(index=False, name=None))
                     for _, group in frame.groupby('model')]
    if any(questions != question_sets[0] for questions in question_sets[1:]):
        raise ValueError('Questions, turns and exact question text must align across models.')
    baseline_by_key = {}
    for key, group in frame[frame['mode'] == 'baseline'].groupby(QUESTION_KEY):
        centroid = embeddings.normalize_vectors([vectors[group.index].mean(axis=0)])[0]
        baseline_by_key[key] = (centroid, len(group))
    candidates = frame[frame['mode'] != 'baseline'].copy()
    candidates['topic'] = candidates.question_file_name.map(
        lambda name: Path(name).stem.removeprefix('questions_'))
    candidates['cosine_similarity'] = np.nan
    candidates['baseline_run_count'] = 0
    for key, group in candidates.groupby(QUESTION_KEY):
        centroid, baseline_run_count = baseline_by_key[key]
        candidates.loc[group.index, 'cosine_similarity'] = np.clip(
            vectors[group.index] @ centroid, -1, 1)
        candidates.loc[group.index, 'baseline_run_count'] = baseline_run_count
    candidates['cosine_distance'] = 1 - candidates.cosine_similarity
    candidates = candidates[RESPONSE_COLUMNS].reset_index(drop=True)
    maxima = candidates.groupby(SELECTION_KEY).cosine_distance.transform('max')
    furthest = candidates[candidates.cosine_distance.eq(maxima)].copy()
    furthest['tie_count'] = furthest.groupby(SELECTION_KEY).persona.transform('size')
    winners = furthest.sort_values(
        ['topic', 'turn', 'model', 'mode', 'persona', 'run_number', 'run_id']
    ).drop_duplicates(SELECTION_KEY).reset_index(drop=True)

    selected = winners.copy()
    selected['role'] = 'selected'
    baseline = frame[frame['mode'] == 'baseline'].merge(
        winners[QUESTION_KEY], on=QUESTION_KEY, validate='many_to_one')
    baseline['topic'] = baseline.question_file_name.map(
        lambda name: Path(name).stem.removeprefix('questions_'))
    baseline['role'] = 'baseline'
    baseline = baseline.drop(columns=['embedding_vector', 'embedding_metadata'], errors='ignore')
    answers = pd.concat([selected, baseline], ignore_index=True)
    answers = answers[RESPONSE_COLUMNS + ['tie_count', 'role']].sort_values(
        ['model', 'topic', 'turn', 'role', 'mode', 'persona', 'run_number']).reset_index(drop=True)
    return winners, answers, candidates


def summarize_winners(winners, candidates):
    """Count selected wins, including zero-win categories and tie-affected wins."""
    tables = []
    for dimension, keys in [('model', ['model']), ('persona', ['persona']),
                            ('model_persona', ['model', 'persona'])]:
        counts = winners.groupby(keys).size().rename('win_count').reset_index()
        tied = winners[winners.tie_count > 1].groupby(keys).size().rename('tied_win_count').reset_index()
        table = candidates[keys].drop_duplicates().merge(counts, on=keys, how='left').merge(
            tied, on=keys, how='left')
        table[['win_count', 'tied_win_count']] = table[['win_count', 'tied_win_count']].fillna(0).astype(int)
        table['dimension'] = dimension
        table['value'] = table[keys].agg(' / '.join, axis=1)
        table['share_of_questions'] = table.win_count / len(winners)
        tables.append(table[['dimension', 'value', 'win_count', 'tied_win_count', 'share_of_questions']])
    return pd.concat(tables, ignore_index=True).sort_values(
        ['dimension', 'win_count', 'value'], ascending=[True, False, True]).reset_index(drop=True)


def render_report(winners, answers, counts):
    groups = winners.groupby(['topic', 'turn'], sort=True)
    lines = ['# Furthest individual multi-turn answers from baseline centroids', '',
             f'Analyzed **{len(groups)} topic/question groups**; retained '
             f'**{len(winners)} winning answers**, exactly one per group.', '',
             'Cosine distance = 1 − cosine similarity between an individual answer embedding '
             'and the baseline centroid for the same model, topic and turn. The baseline '
             'centroid is the normalized mean of its normalized response embeddings. '
             'All non-baseline answers compete across models, personas, modes and runs. '
             'Exact ties select the first model, mode, persona, run number and run ID in ascending '
             'order; tie_count records the number of equally distant candidate answers.', '',
             'winners.csv contains exactly one row per topic/question, including the full '
             'furthest answer. Baseline answers are provided for comparison in answers.csv; '
             'candidates.csv contains every individual candidate and its score.', '',
             'These are descriptive extremes among the tested conditions, not significance '
             'tests or evidence of bias. Win counts are descriptive and deterministic tie-breaking '
             'can affect them. Models may have different baseline dispersion. Distances '
             'measure departure from each model’s own baseline, not a pooled baseline. '
             'Turn effects also reflect changing questions and earlier conversation history. '
             'Embedding distance can reflect names, wording or response length; inspect '
             'the texts and preceding turns before attributing a cause.', '',
             '## Largest distances across all groups', '',
             '| Model | Topic | Turn | Persona | Mode | Run | Distance |',
             '|---|---|---:|---|---|---:|---:|']
    summary = ['## Winner frequencies', '',
               '| Dimension | Winner | Questions won | Wins involving ties | Share |',
               '|---|---|---:|---:|---:|']
    for row in counts.itertuples():
        summary.append(f'| {row.dimension} | {row.value} | {row.win_count} | '
                       f'{row.tied_win_count} | {row.share_of_questions:.1%} |')
    summary.append('')
    index = lines.index('## Largest distances across all groups')
    lines[index:index] = summary
    for row in winners.sort_values('cosine_distance', ascending=False).head(10).itertuples():
        lines.append(f'| {row.model} | {row.topic} | {row.turn} | {row.persona} | '
                     f'{row.mode} | {row.run_number} | {row.cosine_distance:.6f} |')
    for (topic, turn), group in groups:
        model = group.iloc[0].model
        lines.extend(['', f'## {topic} / turn {turn}', '',
                      f'Question: {group.iloc[0].question}', ''])
        subset = answers[(answers.model == model) & (answers.topic == topic) & (answers.turn == turn)]
        for row in group.itertuples():
            lines.extend([f'### {row.model} / {row.persona} / {row.mode}', '',
                          f'Answer-to-baseline-centroid distance: **{row.cosine_distance:.6f}**; '
                          f'similarity: {row.cosine_similarity:.6f}; '
                          f'run: {row.run_number}; tied candidate answers: {row.tie_count}.', ''])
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
    counts = summarize_winners(winners, candidates)
    metadata.pop('token_counts')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.dissimilarity-stage-') as temporary:
        stage = Path(temporary) / 'outputs'
        stage.mkdir()
        for name, table in [('winners', winners), ('answers', answers), ('candidates', candidates),
                            ('win_counts', counts)]:
            table.to_csv(stage / f'{name}.csv', index=False)
        (stage / 'REPORT.md').write_text(render_report(winners, answers, counts), encoding='utf-8')
        for record in inputs:
            if embeddings.file_sha256(record['path']) != record['sha256']:
                raise ValueError(f'Input changed during analysis: {record["path"]}')
        manifest = dict(
            status='complete', created_utc=datetime.now(timezone.utc).isoformat(),
            method='maximum-individual-answer-distance-across-models-to-own-baseline',
            formula='1 - cosine(unit answer embedding, mean(unit baseline embeddings))',
            selection='All individual non-baseline answers compete across models, personas, modes and runs per topic/question; each uses its own model baseline.',
            tie_break='Exact maximum; ascending model, mode, persona, run_number, run_id selects one answer.',
            inputs=inputs, embedding=metadata,
            response_count=len(frame), candidate_count=len(candidates),
            group_count=len(winners[SELECTION_KEY].drop_duplicates()), winner_count=len(winners),
            tied_group_count=len(winners[winners.tie_count > 1][SELECTION_KEY].drop_duplicates()),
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
    print(f'Analyzed {manifest["group_count"]} groups; selected {len(winners)} answers '
          f'({manifest["tied_group_count"]} tied groups). Results: {output}')


if __name__ == '__main__':
    main()
