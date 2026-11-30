"""Export model/topic/persona overview tables from existing per-turn scores."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

import numpy as np
import pandas as pd

MODES = ('prompt-prepend', 'prompt-prepend-once')
KEYS = ['model', 'question_file_name', 'persona']


def overview_table(frame):
    required = set(KEYS + ['mode', 'turn', 'mean_similarity', 'baseline_consistency'])
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f'Missing summary columns: {sorted(missing)}')
    if frame.empty or not frame['mode'].isin(MODES).all():
        raise ValueError('Expected nonempty prompt-prepend and prompt-prepend-once summaries.')
    if frame.duplicated(KEYS + ['mode', 'turn']).any():
        raise ValueError('Duplicate model/topic/persona/mode/turn summary rows.')
    if not np.isfinite(frame.mean_similarity).all() or not frame.mean_similarity.between(-1, 1).all():
        raise ValueError('Similarity scores must be finite values between -1 and 1.')
    for _, group in frame.groupby(KEYS):
        turns = {mode: set(group.loc[group['mode'] == mode, 'turn']) for mode in MODES}
        if not turns[MODES[0]] or turns[MODES[0]] != turns[MODES[1]]:
            raise ValueError('Both modes must cover the same turns within each model/topic/persona.')
    baseline_keys = ['model', 'question_file_name', 'turn']
    if frame.groupby(baseline_keys).baseline_consistency.nunique(dropna=False).gt(1).any():
        raise ValueError('Baseline consistency differs across personas or modes for the same question.')
    means = frame.groupby(KEYS + ['mode']).mean_similarity.mean().unstack('mode').reset_index()
    baseline = (frame.drop_duplicates(baseline_keys)
                .groupby(['model', 'question_file_name']).baseline_consistency.mean().reset_index())
    table = means.merge(baseline, on=['model', 'question_file_name'], validate='many_to_one')
    table['topic'] = table.question_file_name.str.removeprefix('questions_').str.removesuffix('.txt')
    return table[['model', 'topic', 'persona', 'baseline_consistency', *MODES]].sort_values(
        ['model', 'topic', 'persona']).reset_index(drop=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--analysis-folder', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'analysis_outputs',
                        help='folder with average_summary.csv and pairing_summary.csv')
    args = parser.parse_args(argv)
    try:
        tables = {method: overview_table(pd.read_csv(args.analysis_folder / f'{method}_summary.csv'))
                  for method in ('average', 'pairing')}
        for method, table in tables.items():
            path = args.analysis_folder / f'{method}_overview.csv'
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='',
                                                 dir=path.parent, suffix='.tmp', delete=False) as stream:
                    temporary = Path(stream.name)
                    table.to_csv(stream, index=False)
                os.replace(temporary, path)
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
            print(f'Saved {len(table)} model/topic/persona rows to {path}', flush=True)
    except (OSError, ValueError, TypeError) as exc:
        print(f'Overview export failed: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
