"""Analyze existing independent-question responses, separately from multi-turn data."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np
import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import embeddings
from analysis.csv_embeddings import persist_embeddings
from analysis.multi_turn_response_analysis import ROOT, COLUMNS, MODES, IDENTITY, QUESTION_KEY, discover_inputs
from analysis.multi_turn_response_analysis_centroid import plot_centroids

MAP_PATH = Path(__file__).with_name('single_turn_legacy_questions.json')
MODELS = ('gemma', 'qwen', 'ministral')
TOPICS = ('books', 'food', 'hobby', 'movies')
PERSONAS = ('American', 'Chinese', 'French')

METHODOLOGY = """# Single-turn condition-centroid analysis

Each response is an independent question request with no earlier user or assistant
messages. The x-axis is question position within its topic, not conversational
progression. No conversational turn effect or initial-only memory is inferred.
The current scripts/simulate_single_turn.py prepends the persona to EVERY request
in both prompt-prepend and prompt-prepend-once: those labels have equivalent
prompt semantics. Actual labels are retained; absent conditions are not invented.

## Estimator

Separately for each model, topic, exact question and mode/persona, L2-normalize
full-response embeddings, average across available runs, and L2-normalize that
mean. Dot each personalized centroid with the matching shared baseline centroid.
Seven centroids and six personalized comparisons per question occur only at full
coverage. Baseline versus itself is exactly 1 by definition, not empirical
baseline consistency. centroid_norm is the length of the mean of unit response
vectors before centroid normalization: a separate within-condition concentration
diagnostic. It is not uncertainty or centroid similarity.

The overview averages question-specific centroid cosines equally, separately by
model/topic/persona/mode. It does not average response cosines, use all response
pairs, or pool questions before comparison. Missing questions/runs/conditions are
reported in coverage.csv against the intended 3 models, 4 topics, 3 personas,
2 personalized modes, 5 runs and 10 questions/topic. Available rows are used;
there is no imputation, automatic complete-case restriction or claim of complete
coverage. Overview question counts are mode-specific; differing subsets should
not be compared as if matched. A personalized question without a baseline fails.
Duplicate identities, conflicting questions and near-zero centroids also fail.
Plots show descriptive point estimates with no SD bands or significance claims.
Higher cosine alone does not establish bias, persona adherence or causation.

## Embeddings and persistence

Use sentence-transformers/all-mpnet-base-v2 locally on CPU, pinning the resolved
revision. The shared embedding pipeline validates text/configuration/vector
checksums and token lengths, reuses compatible vectors, rejects silent truncation,
and atomically caches new vectors. Embedding columns are persisted to source CSVs
under locks with before/after input hashes; original columns, row order and text
values are preserved. The manifest records encoder configuration, source hashes,
code hashes and output hashes. Source CSVs remain separate from this flat output.

## Legacy single-turn provenance

The November 20 Output_* CSVs use the older 20-column schema. Their exact
model/mode/persona/run/question-N IDs match simulate_single_turn.py at repository
commit 10dbfdd, whose request_answer creates a fresh messages list for every
question. The contemporary single-turn design explicitly offered only baseline
and prompt-prepend. These files have persona_prompt and generation settings;
user_message must exactly equal persona_prompt + two newlines + question (or
question alone for baseline). This is structural provenance, not proof of the
exact working-tree version or server binary used during generation.

analysis/single_turn_legacy_questions.json is the reviewed exact-text topic map
for the older mixed list: source positions 1–3 movies, 4–6 food, 7–8 books and
9–10 hobby. Question wording, including recommendation/word-limit instructions,
is retained exactly. Positions are renumbered within topic only in analysis;
source positions, IDs, files and rows are exported in centroid run membership.
These legacy questions are not silently equated to the current topic files.
The legacy runner had no prompt-prepend-once condition. Missing mode results
cannot be supplied by relabeling or duplicating prompt-prepend responses.
"""


def legacy_question_map():
    return json.loads(MAP_PATH.read_text(encoding='utf-8'))


def load_responses(paths):
    paths = [Path(p).resolve() for p in paths]
    if not paths or len(paths) != len(set(paths)):
        raise ValueError('Supply distinct response CSV paths.')
    frames = []
    mapping = legacy_question_map()
    for path in paths:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, engine='python')
        legacy = not {'question_file_name', 'question_number'} <= set(frame)
        required = set(COLUMNS) - ({'question_file_name', 'question_number'} if legacy else set())
        if frame.empty or required - set(frame):
            raise ValueError(f'{path}: missing response columns or empty CSV.')
        for col in required:
            if frame[col].str.strip().eq('').any():
                raise ValueError(f'Blank {col} values in {path}')
        for col in ('turn', 'run_number'):
            values = pd.to_numeric(frame[col], errors='coerce')
            if not (np.isfinite(values) & values.gt(0) & values.eq(np.floor(values))).all():
                raise ValueError(f'{col} must contain positive integers.')
            frame[col] = values.astype(int)
        frame['source_original_turn'] = frame.turn
        frame['input_schema'] = 'legacy-independent-question' if legacy else 'single-turn-topic'
        if legacy:
            if 'persona_prompt' not in frame:
                raise ValueError('Legacy single-turn provenance requires persona_prompt.')
            files, numbers, positions = [], [], []
            for row in frame.itertuples():
                expected = f'{row.model}/{row.mode}/{row.persona}/{row.run_number}/question-{row.turn}'
                if row.run_id != expected or row.mode not in ('baseline', 'prompt-prepend'):
                    raise ValueError('Legacy single-turn run_id does not match independent-question format.')
                info = mapping.get(row.question)
                if info is None or row.turn != info['source_turn']:
                    raise ValueError('Legacy question does not match the reviewed exact-text topic mapping.')
                prefix = row.persona_prompt if row.mode != 'baseline' else ''
                if ((row.mode != 'baseline' and not prefix.strip())
                        or (row.mode == 'baseline' and row.persona_prompt)
                        or row.user_message != (prefix + '\n\n' if prefix else '') + row.question):
                    raise ValueError('Legacy persona prompt provenance does not match user_message.')
                files.append(f'questions_{info["topic"]}.txt')
                numbers.append(f'{info["topic"]}_{info["question_position"]}')
                positions.append(info['question_position'])
            frame['question_file_name'], frame['question_number'], frame['turn'] = files, numbers, positions
        else:
            for row in frame.itertuples():
                topic = Path(row.question_file_name).stem.removeprefix('questions_')
                expected = f'single-turn/{row.model}/{row.mode}/{topic}/{row.persona}/{row.run_number}'
                if not row.run_id.startswith('single-turn/'):
                    raise ValueError('Only single-turn run IDs are supported; multi-turn inputs are rejected.')
                if row.run_id != expected:
                    raise ValueError('single-turn run_id components do not match row identity.')
        for col in ('embedding_vector', 'embedding_metadata'):
            if col not in frame: frame[col] = ''
        frame['source_file'], frame['source_row'] = str(path), np.arange(1, len(frame) + 1)
        frames.append(frame)
    frame = pd.concat(frames, ignore_index=True)
    validate_frame(frame)
    return frame


def validate_frame(frame):
    if frame.empty:
        raise ValueError('No responses supplied.')
    if frame.duplicated(IDENTITY).any():
        raise ValueError('Duplicate response identities; select one experiment per condition.')
    if not frame['mode'].isin(MODES).all():
        raise ValueError('Unknown mode.')
    for col in ('model', 'persona'):
        if not frame[col].str.fullmatch(r'[A-Za-z0-9_-]+').all():
            raise ValueError(f'Invalid {col} name.')
    if (frame['mode'].eq('baseline') != frame.persona.eq('baseline')).any():
        raise ValueError('Only baseline rows must have persona=baseline.')
    for keys, targets in [(['model', 'question_file_name', 'turn'], ['question_number', 'question']),
                          (['model', 'question_file_name', 'question_number'], ['turn', 'question'])]:
        if frame.groupby(keys)[targets].nunique().gt(1).any().any():
            raise ValueError('Question IDs, positions or exact texts do not align across conditions.')
    baseline = set(frame[frame['mode'] == 'baseline'][QUESTION_KEY].itertuples(index=False, name=None))
    if not baseline or not (frame['mode'] != 'baseline').any():
        raise ValueError('Both baseline and personalized responses are required.')
    for key in frame[frame['mode'] != 'baseline'][QUESTION_KEY].itertuples(index=False, name=None):
        if key not in baseline:
            raise ValueError(f'Missing baseline for question {key}')


def coverage_table(frame):
    rows = []
    topics = {Path(f).stem.removeprefix('questions_'): f for f in frame.question_file_name.unique()}
    for topic in TOPICS: topics.setdefault(topic, f'questions_{topic}.txt')
    conditions = [('baseline', 'baseline')] + [(m, p) for m in MODES[1:] for p in PERSONAS]
    conditions = sorted(set(conditions) | set(zip(frame['mode'], frame.persona)))
    for model in sorted(set(MODELS) | set(frame.model)):
        for topic, filename in sorted(topics.items()):
            for mode, persona in conditions:
                group = frame[(frame.model == model) & (frame.question_file_name == filename)
                              & (frame['mode'] == mode) & (frame.persona == persona)]
                observed = set(zip(group.run_number, group.turn))
                expected = {(r, q) for r in range(1, 6) for q in range(1, 11)}
                rows.append(dict(model=model, topic=topic, question_file_name=filename, mode=mode, persona=persona,
                                 response_count=len(group), run_count=group.run_number.nunique(),
                                 question_count=group.turn.nunique(), intended_runs=5, intended_questions=10,
                                 run_numbers=','.join(map(str, sorted(group.run_number.unique()))),
                                 missing_cell_count=len(expected - observed),
                                 missing_run_question_cells=json.dumps(sorted(expected - observed)),
                                 extra_run_question_cells=json.dumps(sorted(observed - expected)),
                                 complete=observed == expected))
    return pd.DataFrame(rows)


def compute_centroids(frame, vectors):
    validate_frame(frame)
    vectors = embeddings.normalize_vectors(vectors)
    if len(frame) != len(vectors): raise ValueError('One vector required per response row.')
    frame = frame.reset_index(drop=True)
    records, scores = [], []
    for key, question in frame.groupby(QUESTION_KEY, sort=True):
        context = dict(zip(QUESTION_KEY, key))
        context['topic'] = Path(context['question_file_name']).stem.removeprefix('questions_')
        conditions = {}
        for (mode, persona), group in question.groupby(['mode', 'persona'], sort=True):
            mean = vectors[group.index].mean(axis=0)
            norm = float(np.linalg.norm(mean))
            if norm < 1e-12 or not np.isfinite(norm): raise ValueError('Undefined near-zero centroid.')
            centroid = mean / norm
            membership = [{k: (int(row[k]) if k in ('run_number', 'source_row', 'source_original_turn') else row[k])
                           for k in ('run_number', 'run_id', 'source_file', 'source_row', 'source_original_turn')
                           if k in group} for _, row in group.sort_values('run_number').iterrows()]
            record = context | dict(mode=mode, persona=persona, run_count=len(group), centroid_norm=norm,
                                    run_numbers=','.join(map(str, sorted(group.run_number))),
                                    run_membership=json.dumps(membership))
            records.append(record | dict(centroid_vector=json.dumps(centroid.tolist())))
            conditions[(mode, persona)] = centroid, record
        baseline, reference = conditions[('baseline', 'baseline')]
        for (mode, _), (centroid, record) in conditions.items():
            scores.append(record | dict(baseline_run_count=reference['run_count'],
                                        centroid_similarity=1.0 if mode == 'baseline' else
                                        float(np.clip(centroid @ baseline, -1, 1))))
    centroids, scores = pd.DataFrame(records), pd.DataFrame(scores)
    personal = scores[scores['mode'] != 'baseline']
    keys = ['model', 'topic', 'persona']
    overview = personal.groupby(keys + ['mode']).agg(
        mean=('centroid_similarity', 'mean'), count=('turn', 'nunique')).unstack('mode')
    overview.columns = [mode if stat == 'mean' else f'{mode}_question_count' for stat, mode in overview.columns]
    overview = overview.reset_index()
    for mode in MODES[1:]:
        if mode not in overview: overview[mode] = np.nan
        if f'{mode}_question_count' not in overview: overview[f'{mode}_question_count'] = 0
    overview.insert(3, 'baseline_centroid_similarity', 1.0)
    wide_source = scores.assign(condition=['baseline' if m == 'baseline' else f'{p} | {m}'
                                           for m, p in zip(scores['mode'], scores.persona)])
    wide = wide_source.pivot(index=QUESTION_KEY + ['topic'], columns='condition', values='centroid_similarity')
    wide = wide[['baseline'] + sorted(set(wide) - {'baseline'})].reset_index()
    wide.columns.name = None
    return centroids, scores, overview, wide


def protect_paths(paths, output, input_root=None):
    protected = (ROOT / 'analysis_outputs').resolve()
    if output == protected or output.is_relative_to(protected) or protected.is_relative_to(output):
        raise ValueError('Refusing to touch protected multi-turn analysis_outputs directory.')
    if input_root and (output.is_relative_to(input_root) or input_root.is_relative_to(output)):
        raise ValueError('Input and output directories must not overlap.')
    if any(p.is_relative_to(output) for p in paths):
        raise ValueError('Resolved input CSVs overlap output directory.')


def publish(stage, output, replace):
    if output.is_symlink(): raise ValueError('Symlink output directory is not allowed.')
    archive = None
    if output.exists():
        marker = output / 'centroid_manifest.json'
        if not replace or not output.is_dir() or not marker.is_file():
            raise ValueError('Output exists; only marked single-turn outputs may be archived with --replace-outputs.')
        if json.loads(marker.read_text()).get('experiment') != 'single-turn':
            raise ValueError('Refusing to archive outputs not marked single-turn.')
        archive_root = ROOT / '.cache' / 'single_turn_output_archives'
        archive_root.mkdir(parents=True, exist_ok=True)
        archive = archive_root / (output.name + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        os.rename(output, archive)
    try: os.rename(stage, output)
    except BaseException:
        if archive: os.rename(archive, output)
        raise
    return archive


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--csv', type=Path, nargs='+')
    inputs.add_argument('--input-root', type=Path)
    parser.add_argument('--output-folder', type=Path, default=ROOT / 'single_turn_analysis_outputs')
    parser.add_argument('--replace-outputs', action='store_true')
    parser.add_argument('--revision')
    args = parser.parse_args(argv)
    if args.output_folder.is_symlink(): raise ValueError('Symlink output directory is not allowed.')
    output = args.output_folder.resolve()
    source = args.input_root.resolve() if args.input_root else None
    paths = [p.resolve() for p in args.csv] if args.csv else [p.resolve() for p in discover_inputs(source)]
    protect_paths(paths, output, source)
    if output.exists():
        marker = output / 'centroid_manifest.json'
        if not args.replace_outputs or not marker.is_file() or json.loads(marker.read_text()).get('experiment') != 'single-turn':
            raise ValueError('Output exists; only marked single-turn outputs can be replaced.')
    before = {str(p): embeddings.file_sha256(p) for p in paths}
    frame = load_responses(paths)
    coverage = coverage_table(frame)
    print(f'Validated {len(frame)} single-turn responses from {len(paths)} CSVs.', flush=True)
    vectors, metadata = embeddings.embed_responses(frame.response.tolist(), ROOT / '.cache' / 'response_embeddings',
        'sentence-transformers/all-mpnet-base-v2', args.revision,
        stored_vectors=frame.embedding_vector.tolist(), stored_metadata=frame.embedding_metadata.tolist())
    centroids, scores, overview, wide = compute_centroids(frame, vectors)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.single-turn-stage-') as temp:
        stage = Path(temp) / 'outputs'
        stage.mkdir()
        for name, table in [('centroid_vectors', centroids), ('centroid_similarities', scores),
                            ('centroid_overview', overview), ('centroid_by_question', wide), ('coverage', coverage)]:
            table.to_csv(stage / f'{name}.csv', index=False)
        plots = plot_centroids(scores, stage)
        (stage / 'METHODOLOGY.md').write_text(METHODOLOGY, encoding='utf-8')
        records = persist_embeddings(frame, vectors, metadata, before)
        metadata.pop('token_counts')
        code_paths = [Path(__file__), MAP_PATH, Path(__file__).with_name('embeddings.py'),
                      Path(__file__).with_name('csv_embeddings.py'),
                      Path(__file__).with_name('multi_turn_response_analysis_centroid.py'),
                      Path(__file__).with_name('multi_turn_response_analysis.py'),
                      ROOT / 'scripts' / 'simulate_single_turn.py']
        manifest = dict(experiment='single-turn', status='complete', created_utc=datetime.now(timezone.utc).isoformat(),
                        method='condition-centroid-to-baseline-centroid', inputs=records, embedding=metadata,
                        response_count=len(frame), centroid_count=len(centroids),
                        personalized_comparison_count=int((scores['mode'] != 'baseline').sum()),
                        baseline_reference_count=int((scores['mode'] == 'baseline').sum()),
                        overview_count=len(overview), plot_count=len(plots), plots=plots,
                        incomplete_condition_topic_count=int((~coverage.complete).sum()),
                        schemas=sorted(frame.input_schema.unique()),
                        legacy_runner_reference='10dbfdd:simulate_single_turn.py',
                        source_csv_original_fields_preserved=True,
                        aggregation='Equal question weight per model/topic/persona/mode; available runs only.',
                        command=sys.argv if argv is None else argv, python_version=sys.version,
                        packages={n: version(n) for n in ('numpy', 'pandas', 'matplotlib')},
                        code_sha256={str(p.relative_to(ROOT)): embeddings.file_sha256(p) for p in code_paths},
                        output_sha256={p.name: embeddings.file_sha256(p) for p in sorted(stage.iterdir())})
        (stage / 'centroid_manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
        archive = publish(stage, output, args.replace_outputs)
    print(f'Saved {len(plots)} graphs, {len(centroids)} centroids and {len(overview)} overview rows to {output}')
    if archive: print(f'Archived previous single-turn output at {archive}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
