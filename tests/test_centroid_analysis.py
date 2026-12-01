"""Numerical regression tests for the final condition-centroid estimator."""
import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis import multi_turn_response_analysis_centroid as analysis


def fixture():
    rows, vectors = [], []
    for turn in (1, 2):
        for mode, persona, values in [
            ('baseline', 'baseline', [[2, 0], [1, 0]]),
            ('prompt-prepend', 'American', [[1, 0], [0, 3]]),
            ('prompt-prepend-once', 'American', [[0, 1], [0, 1]]),
            ('prompt-prepend', 'French', [[-1, 0], [-1, 0]]),
            ('prompt-prepend-once', 'French', [[1, 0], [1, 0]]),
        ]:
            for run, vector in enumerate(values, 1):
                rows.append(dict(model='qwen', question_file_name='questions_books.txt',
                                 question_number=f'books_{turn}', question=f'Question {turn}',
                                 turn=turn, mode=mode, persona=persona, run_number=run))
                vectors.append(vector)
    return pd.DataFrame(rows), np.array(vectors, dtype=float)


class CentroidTests(unittest.TestCase):
    def test_condition_centroid_cosine_is_not_mean_response_cosine(self):
        frame, vectors = fixture()
        centroids, scores, overview, wide = analysis.compute_centroids(frame, vectors)
        american = scores[(scores.persona == 'American') & (scores['mode'] == 'prompt-prepend')]
        np.testing.assert_allclose(american.centroid_similarity, np.sqrt(.5))
        self.assertFalse(np.isclose(american.centroid_similarity.iloc[0], .5))
        self.assertEqual(len(centroids), 10)
        self.assertEqual(len(wide), 2)
        self.assertTrue(scores[scores['mode'] == 'baseline'].centroid_similarity.eq(1).all())
        self.assertEqual(overview.set_index('persona').loc['French', 'prompt-prepend'], -1)
        self.assertEqual(overview.set_index('persona').loc['French', 'prompt-prepend-once'], 1)

    def test_turns_are_scored_separately_and_overview_weights_turns_equally(self):
        frame, vectors = fixture()
        mask = (frame.turn == 2) & (frame['mode'] == 'prompt-prepend') & (frame.persona == 'American')
        vectors[mask] = [1, 0]
        _, scores, overview, _ = analysis.compute_centroids(frame, vectors)
        got = overview.set_index('persona').loc['American', 'prompt-prepend']
        self.assertAlmostEqual(got, (np.sqrt(.5) + 1) / 2)
        self.assertEqual(len(scores), 10)

    def test_cancelled_centroid_and_mismatched_vector_count_fail(self):
        frame, vectors = fixture()
        vectors[1] = [-1, 0]
        with self.assertRaisesRegex(ValueError, 'centroid'):
            analysis.compute_centroids(frame, vectors)
        with self.assertRaisesRegex(ValueError, 'vector'):
            analysis.compute_centroids(frame, vectors[:-1])

    def test_missing_mode_turn_and_run_are_rejected(self):
        frame, vectors = fixture()
        for mask in [
            ~((frame.turn == 2) & (frame.persona == 'American') & (frame['mode'] == 'prompt-prepend')),
            ~((frame.run_number == 2) & (frame.turn == 2) & (frame.persona == 'American')),
            frame.turn != 1,
        ]:
            with self.subTest(remaining=int(mask.sum())), self.assertRaisesRegex(ValueError, 'coverage'):
                analysis.compute_centroids(frame[mask], vectors[mask])


class PublicationTests(unittest.TestCase):
    def test_rejects_symlink_input_target_within_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / 'source', root / 'output'
            source.mkdir()
            output.mkdir()
            target = output / 'responses.csv'
            target.write_text('source data must stay here')
            (source / 'linked.csv').symlink_to(target)
            with self.assertRaisesRegex(ValueError, 'overlap'):
                analysis.main(['--input-root', str(source), '--output-folder', str(output),
                               '--replace-outputs'])
            self.assertEqual(target.read_text(), 'source data must stay here')

    def test_previous_outputs_are_archived_without_losing_nested_files(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(analysis, 'ROOT', Path(temp)):
            root = Path(temp)
            output, stage = root / 'analysis_outputs', root / 'stage'
            (output / 'old_nested').mkdir(parents=True)
            (output / 'old_nested' / 'pilot.csv').write_text('old data')
            stage.mkdir()
            (stage / 'new.csv').write_text('new data')
            with self.assertRaisesRegex(ValueError, 'Output exists'):
                analysis.publish(stage, output)
            archive = analysis.publish(stage, output, replace=True)
            self.assertEqual((archive / 'old_nested' / 'pilot.csv').read_text(), 'old data')
            self.assertEqual([p.name for p in output.iterdir()], ['new.csv'])

    def test_failed_publish_restores_previous_outputs(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(analysis, 'ROOT', Path(temp)):
            root = Path(temp)
            output = root / 'analysis_outputs'
            output.mkdir()
            (output / 'old.csv').write_text('old data')
            with self.assertRaises(FileNotFoundError):
                analysis.publish(root / 'missing-stage', output, replace=True)
            self.assertEqual((output / 'old.csv').read_text(), 'old data')


if __name__ == '__main__':
    unittest.main()
