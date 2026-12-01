"""Selection must expose the answers behind the winning condition centroid."""
import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis.most_dissimilar_centroids import analyze, main
from analysis.embeddings import file_sha256


def fixture():
    rows, vectors = [], []
    for model in ('qwen', 'gemma'):
        for topic in ('books', 'food'):
            for turn in (1, 2):
                for mode, persona, values in [
                    ('baseline', 'baseline', [[2, 0], [1, 0]]),
                    ('prompt-prepend', 'American', [[0, 2], [0, 1]]),
                    ('prompt-prepend-once', 'American', [[1, 0], [1, 0]]),
                    ('prompt-prepend', 'French', [[1, 0], [1, 0]]),
                    ('prompt-prepend-once', 'French', [[-2, 0], [0, 1]]),
                ]:
                    for run, vector in enumerate(values, 1):
                        rows.append(dict(model=model, question_file_name=f'questions_{topic}.txt',
                                         question_number=f'{topic}_{turn}', question=f'{topic} Q{turn}',
                                         turn=turn, mode=mode, persona=persona, run_number=run,
                                         run_id=f'multi-turn/{model}/{mode}/{topic}/{persona}/{run}',
                                         user_message=f'Persona {persona}: {topic} Q{turn}',
                                         response=f'{model}/{topic}/{turn}/{mode}/{persona}/{run}',
                                         timestamp='2026-12-02T00:00:00Z',
                                         source_file='input.csv', source_row=len(rows) + 1))
                        vectors.append(vector)
    return pd.DataFrame(rows), np.array(vectors, dtype=float)


class SelectionTests(unittest.TestCase):
    def test_selects_centroid_across_both_modes_and_all_personas_per_group(self):
        frame, vectors = fixture()
        # A separate group must be able to select the other mode/persona.
        mask = (frame.model == 'qwen') & (frame.question_number == 'books_2')
        vectors[mask & (frame.persona == 'French') &
                (frame['mode'] == 'prompt-prepend-once')] = [1, 0]
        winners, answers, candidates = analyze(frame, vectors)
        self.assertEqual(len(winners), 8)
        special = winners[(winners.model == 'qwen') & (winners.question_number == 'books_2')]
        self.assertEqual(special.iloc[0]['mode'], 'prompt-prepend')
        self.assertEqual(special.iloc[0].persona, 'American')
        other = winners.drop(special.index)
        self.assertTrue(other.persona.eq('French').all())
        self.assertTrue(other['mode'].eq('prompt-prepend-once').all())
        np.testing.assert_allclose(other.cosine_distance, 1 + np.sqrt(.5))
        self.assertEqual(len(candidates), 32)
        self.assertEqual(len(answers), 32)
        self.assertEqual(set(answers.role), {'selected', 'baseline'})
        for row in winners.itertuples():
            selected = answers[(answers.model == row.model) &
                               (answers.question_number == row.question_number) &
                               (answers.role == 'selected')]
            self.assertEqual(set(selected.run_number), {1, 2})
            self.assertTrue(selected.persona.eq(row.persona).all())
            self.assertTrue(selected['mode'].eq(row.mode).all())
        self.assertEqual(set(answers.response), set(frame.loc[
            (frame['mode'] == 'baseline') |
            ((frame.persona == 'French') & (frame['mode'] == 'prompt-prepend-once') & ~mask) |
            (mask & (frame.persona == 'American') & (frame['mode'] == 'prompt-prepend')),
            'response']))

    def test_retains_ties_without_duplicating_baseline_answers(self):
        frame, vectors = fixture()
        vectors[(frame.persona == 'French') & (frame['mode'] == 'prompt-prepend-once')] = [0, 1]
        winners, answers, _ = analyze(frame, vectors)
        self.assertEqual(len(winners), 16)
        self.assertTrue(winners.tie_count.eq(2).all())
        self.assertEqual(len(answers[answers.role == 'baseline']), 16)
        self.assertEqual(len(answers[answers.role == 'selected']), 32)
        np.testing.assert_allclose(winners.cosine_distance, 1)

    def test_missing_run_is_rejected_instead_of_ranking_incomplete_centroids(self):
        frame, vectors = fixture()
        with self.assertRaisesRegex(ValueError, 'coverage'):
            analyze(frame.iloc[:-1], vectors[:-1])


class OutputTests(unittest.TestCase):
    def test_cli_publishes_answers_and_provenance_without_changing_inputs(self):
        frame, vectors = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, output = root / 'source', root / 'output'
            source.mkdir()
            path = source / 'responses.csv'
            frame.to_csv(path, index=False)
            before = file_sha256(path)
            # Only replace the embedding runtime; exercise real CSV loading,
            # centroid calculation, joins, publication and report rendering.
            with patch('analysis.most_dissimilar_centroids.embeddings.embed_responses',
                       return_value=(vectors, {'token_counts': []})):
                main(['--input-root', str(source), '--output-folder', str(output)])
            self.assertEqual(file_sha256(path), before)
            winners = pd.read_csv(output / 'winners.csv')
            answers = pd.read_csv(output / 'answers.csv')
            self.assertEqual(len(winners), 8)
            self.assertEqual(len(answers), 32)
            self.assertIn('gemma/books/1/prompt-prepend-once/French/1',
                          (output / 'REPORT.md').read_text())
            manifest = json.loads((output / 'manifest.json').read_text())
            self.assertEqual(manifest['inputs'][0]['sha256'], before)
            for name, digest in manifest['output_sha256'].items():
                self.assertEqual(file_sha256(output / name), digest)
            with self.assertRaisesRegex(ValueError, 'already exists'):
                main(['--input-root', str(source), '--output-folder', str(output)])
            self.assertEqual(file_sha256(path), before)

    def test_refuses_output_inside_input_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'overlap'):
                main(['--input-root', str(source), '--output-folder', str(source / 'out')])
            link = source / 'link'
            link.symlink_to(source / 'missing')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                main(['--input-root', str(source), '--output-folder', str(link)])


if __name__ == '__main__':
    unittest.main()
