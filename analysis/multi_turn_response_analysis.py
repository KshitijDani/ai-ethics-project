"""Response CSV identity validation and coverage shared by centroid analyses."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODES = ('baseline', 'prompt-prepend', 'prompt-prepend-once')
COLUMNS = ('model', 'mode', 'persona', 'question_file_name', 'question_number',
           'run_id', 'run_number', 'turn', 'question', 'user_message', 'response', 'timestamp')
QUESTION_KEY = ['model', 'question_file_name', 'question_number', 'turn', 'question']
IDENTITY = ['model', 'mode', 'persona', 'question_file_name', 'run_number', 'turn']


def discover_inputs(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f'Input root is not a directory: {root}')
    paths = sorted(root.rglob('*.csv'))
    if not paths:
        raise ValueError(f'No response CSVs found beneath {root}')
    return paths


def load_responses(paths):
    paths = [Path(path).resolve() for path in paths]
    if not paths:
        raise ValueError('Supply at least one response CSV.')
    if len(set(paths)) != len(paths):
        raise ValueError('Duplicate input CSV paths.')
    frames = []
    for path in paths:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, engine='python')
        missing = set(COLUMNS) - set(frame.columns)
        if missing:
            raise ValueError(f'{path}: missing response columns {sorted(missing)}')
        if frame.empty:
            raise ValueError(f'{path}: no response rows.')
        embedding_columns = [column for column in ('embedding_vector', 'embedding_metadata')
                             if column in frame]
        frame = frame[list(COLUMNS) + embedding_columns].copy()
        for column in ('embedding_vector', 'embedding_metadata'):
            if column not in frame:
                frame[column] = ''
        frame['source_file'] = str(path)
        frame['source_row'] = np.arange(1, len(frame) + 1)
        frames.append(frame)
    frame = pd.concat(frames, ignore_index=True)
    for column in COLUMNS:
        if frame[column].str.strip().eq('').any():
            raise ValueError(f'Input contains blank {column} values.')
    for column in ('turn', 'run_number'):
        values = pd.to_numeric(frame[column], errors='coerce')
        if not (np.isfinite(values) & values.gt(0) & values.eq(np.floor(values))).all():
            raise ValueError(f'{column} must contain positive integers.')
        frame[column] = values.astype(int)
    if not frame['mode'].isin(MODES).all():
        raise ValueError('Unknown mode; expected baseline, prompt-prepend, or prompt-prepend-once.')
    for column in ('model', 'persona'):
        if not frame[column].str.fullmatch(r'[A-Za-z0-9_-]+').all():
            raise ValueError(f'{column} must use filename-safe names (letters, digits, _ or -).')
    if not frame.run_id.str.startswith('multi-turn/').all():
        raise ValueError('Only multi-turn run IDs are supported; do not mix single-turn results.')
    if (frame['mode'].eq('baseline') != frame.persona.eq('baseline')).any():
        raise ValueError('Only baseline rows must have persona=baseline.')
    if frame.duplicated(IDENTITY).any():
        raise ValueError('Duplicate response identities; choose one experiment per condition.')
    # Turn and question ID must each map to one exact question within a model/topic.
    for keys, targets in [(['model', 'question_file_name', 'turn'], ['question_number', 'question']),
                          (['model', 'question_file_name', 'question_number'], ['turn', 'question'])]:
        if frame.groupby(keys)[targets].nunique().gt(1).any().any():
            raise ValueError('Question IDs, turns, or exact question text do not align across conditions.')
    run_keys = ['model', 'mode', 'persona', 'question_file_name', 'run_number']
    if frame.groupby(run_keys).run_id.nunique().gt(1).any():
        raise ValueError('A repetition has inconsistent run_id values.')
    if frame.groupby('run_id')[run_keys].nunique().gt(1).any().any():
        raise ValueError('A run_id identifies multiple conversations.')
    baseline = frame[frame['mode'] == 'baseline']
    if baseline.empty:
        raise ValueError('No baseline responses were supplied.')
    personalized = frame[frame['mode'] != 'baseline']
    if personalized.empty:
        raise ValueError('No personalized responses were supplied.')
    baseline_keys = set(baseline[QUESTION_KEY].itertuples(index=False, name=None))
    for key in personalized[QUESTION_KEY].itertuples(index=False, name=None):
        if key not in baseline_keys:
            raise ValueError(f'Missing baseline for question: {key}')
    return frame


def coverage_table(frame):
    rows = []
    keys = ['model', 'mode', 'persona', 'question_file_name']
    for key, group in frame.groupby(keys, sort=True):
        model, _, _, topic = key
        topic_rows = frame[(frame.model == model) & (frame.question_file_name == topic)]
        # Expose numeric gaps as incomplete coverage, including gaps in all conditions.
        expected = set(range(1, int(topic_rows.turn.max()) + 1))
        complete = sum(set(run.turn) == expected for _, run in group.groupby('run_number'))
        rows.append(dict(zip(keys, key)) | dict(
            response_count=len(group), run_count=group.run_number.nunique(),
            complete_run_count=complete, expected_turn_count=len(expected),
            observed_turn_count=group.turn.nunique(),
            run_numbers=','.join(map(str, sorted(group.run_number.unique()))),
            missing_turns=','.join(map(str, sorted(expected - set(group.turn)))),
        ))
    return pd.DataFrame(rows)
