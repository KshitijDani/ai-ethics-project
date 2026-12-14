"""Select exactly one original answer furthest per question across all models."""
import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis.most_dissimilar_centroids import analyze, main, summarize_winners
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
    def test_selects_individual_answer_across_modes_personas_and_runs(self):
        frame, vectors = fixture()
        mask = frame.question_number == 'books_2'
        vectors[mask & (frame.persona == 'French') &
                (frame['mode'] == 'prompt-prepend-once')] = [1, 0]
        vectors[mask & frame.model.eq('qwen') & frame.persona.eq('American') &
                frame['mode'].eq('prompt-prepend')] = [-1, 0]
        winners, answers, candidates = analyze(frame, vectors)
        self.assertEqual(len(winners), 4)
        self.assertFalse(winners.duplicated(['question_file_name', 'turn']).any())
        special = winners[(winners.model == 'qwen') & (winners.question_number == 'books_2')]
        self.assertEqual(special.iloc[0]['mode'], 'prompt-prepend')
        self.assertEqual(special.iloc[0].persona, 'American')
        other = winners.drop(special.index)
        self.assertTrue(other.persona.eq('French').all())
        self.assertTrue(other['mode'].eq('prompt-prepend-once').all())
        self.assertTrue(other.run_number.eq(1).all())
        # Individual [-2, 0] is opposite the baseline, even though its
        # condition also contains [0, 1] and has a less distant centroid.
        np.testing.assert_allclose(other.cosine_distance, 2)
        self.assertEqual(len(candidates), 64)
        self.assertEqual(len(answers), 12)
        self.assertEqual(len(answers[answers.role == 'selected']), 4)
        self.assertEqual(len(answers[answers.role == 'baseline']), 8)
        for row in winners.itertuples():
            original = frame[frame.run_id.eq(row.run_id) & frame.turn.eq(row.turn)].iloc[0]
            self.assertEqual(row.response, original.response)
            self.assertEqual(row.source_row, original.source_row)

    def test_exact_ties_choose_one_answer_deterministically(self):
        frame, vectors = fixture()
        vectors[(frame.persona == 'French') & (frame['mode'] == 'prompt-prepend-once')] = [0, 1]
        winners, answers, _ = analyze(frame, vectors)
        self.assertEqual(len(winners), 4)
        self.assertTrue(winners.tie_count.eq(8).all())
        self.assertTrue(winners.persona.eq('American').all())
        self.assertTrue(winners.model.eq('gemma').all())
        self.assertTrue(winners['mode'].eq('prompt-prepend').all())
        self.assertTrue(winners.run_number.eq(1).all())
        self.assertEqual(len(answers[answers.role == 'baseline']), 8)
        self.assertEqual(len(answers[answers.role == 'selected']), 4)
        np.testing.assert_allclose(winners.cosine_distance, 1)
        order = np.arange(len(frame))[::-1]
        shuffled, _, _ = analyze(frame.iloc[order], vectors[order])
        pd.testing.assert_frame_equal(winners, shuffled)

    def test_baseline_averages_normalized_embeddings_before_comparing_answers(self):
        frame, vectors = fixture()
        vectors[(frame['mode'] == 'baseline') & (frame.run_number == 2)] = [0, 3]
        winners, _, _ = analyze(frame, vectors)
        np.testing.assert_allclose(winners.cosine_distance, 1 + np.sqrt(.5))
        np.testing.assert_allclose(winners.cosine_similarity, -np.sqrt(.5))
        self.assertTrue(winners.baseline_run_count.eq(2).all())

    def test_cancelling_personalized_answers_are_still_valid_individual_candidates(self):
        frame, vectors = fixture()
        mask = (frame.persona == 'French') & (frame['mode'] == 'prompt-prepend-once')
        vectors[mask & frame.run_number.eq(1)] = [-1, 0]
        vectors[mask & frame.run_number.eq(2)] = [1, 0]
        winners, _, _ = analyze(frame, vectors)
        self.assertEqual(len(winners), 4)
        np.testing.assert_allclose(winners.cosine_distance, 2)

    def test_model_distances_use_separate_baseline_centroids(self):
        frame, vectors = fixture()
        vectors[frame.model.eq('gemma') & frame['mode'].eq('baseline')] = [0, 1]
        winners, answers, candidates = analyze(frame, vectors)
        self.assertTrue(winners.model.eq('qwen').all())
        self.assertTrue(answers.model.eq('qwen').all())
        gemma = candidates[candidates.model.eq('gemma') &
                           candidates.persona.eq('French') &
                           candidates['mode'].eq('prompt-prepend-once') &
                           candidates.run_number.eq(1)]
        np.testing.assert_allclose(gemma.cosine_distance, 1)
        counts = summarize_winners(winners, candidates)
        models = counts[counts.dimension.eq('model')].set_index('value')
        self.assertEqual(models.loc['qwen', 'win_count'], 4)
        self.assertEqual(models.loc['gemma', 'win_count'], 0)

    def test_cross_model_question_mismatch_is_rejected(self):
        frame, vectors = fixture()
        frame.loc[frame.model.eq('gemma') & frame.question_number.eq('books_1'), 'question'] = 'Other question'
        with self.assertRaisesRegex(ValueError, 'across models'):
            analyze(frame, vectors)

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
            self.assertEqual(len(winners), 4)
            self.assertEqual(len(answers), 12)
            self.assertTrue((output / 'win_counts.csv').exists())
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
