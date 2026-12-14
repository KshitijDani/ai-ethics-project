"""Single-turn identity, sparse coverage, estimator and publication regressions."""
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from tests.test_centroid_analysis import fixture


def module():
    return importlib.import_module('analysis.single_turn_response_analysis_centroid')


def current_rows():
    frame, vectors = fixture()
    frame['run_id'] = [f'single-turn/{r.model}/{r.mode}/books/{r.persona}/{r.run_number}'
                       for r in frame.itertuples()]
    frame['user_message'] = frame.question
    frame['response'] = ['Answer ' + str(i) for i in range(len(frame))]
    frame['timestamp'] = '2026-11-20T00:00:00+00:00'
    return frame, vectors


class SingleTurnTests(unittest.TestCase):
    def test_numerics_equal_question_weight_and_missing_mode_coverage(self):
        a = module()
        frame, vectors = current_rows()
        mask = frame['mode'] != 'prompt-prepend-once'
        frame, vectors = frame[mask].reset_index(drop=True), vectors[mask]
        centroids, scores, overview, wide = a.compute_centroids(frame, vectors)
        self.assertEqual(len(centroids), 6)
        got = overview.set_index('persona').loc['American', 'prompt-prepend']
        self.assertAlmostEqual(got, np.sqrt(.5))
        self.assertNotAlmostEqual(got, .5)
        self.assertTrue(scores[scores['mode'] == 'baseline'].centroid_similarity.eq(1).all())
        coverage = a.coverage_table(frame)
        missing = coverage[(coverage.model == 'qwen') & (coverage.topic == 'books')
                           & (coverage['mode'] == 'prompt-prepend-once')]
        self.assertTrue(missing.response_count.eq(0).all())
        self.assertEqual(len(coverage), 84)
        self.assertEqual(len(wide), 2)
        vectors[(frame.turn == 2) & (frame.persona == 'American')] = [1, 0]
        got = a.compute_centroids(frame, vectors)[2].set_index('persona').loc['American', 'prompt-prepend']
        self.assertAlmostEqual(got, (np.sqrt(.5) + 1) / 2)

    def test_near_zero_centroid_and_duplicate_rejected(self):
        a = module()
        frame, vectors = current_rows()
        vectors[1] = [-1, 0]
        with self.assertRaisesRegex(ValueError, 'centroid'):
            a.compute_centroids(frame, vectors)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            a.compute_centroids(pd.concat([frame, frame.iloc[:1]]), np.vstack([vectors, vectors[:1]]))

    def test_current_identity_alignment_and_multi_turn_rejection(self):
        a = module()
        frame, _ = current_rows()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'responses.csv'
            frame.to_csv(path, index=False)
            loaded = a.load_responses([path])
            self.assertEqual(len(loaded), len(frame))
            for mutation, message in [('multi', 'single-turn'), ('identity', 'run_id'),
                                      ('question', 'align'), ('duplicate', 'Duplicate')]:
                bad = frame.copy()
                if mutation == 'multi': bad['run_id'] = bad.run_id.str.replace('single-turn/', 'multi-turn/')
                if mutation == 'identity': bad.loc[0, 'run_id'] = 'single-turn/qwen/baseline/books/baseline/9'
                if mutation == 'question': bad.loc[0, 'question'] = 'different'
                if mutation == 'duplicate': bad = pd.concat([bad, bad.iloc[:1]])
                bad.to_csv(path, index=False)
                with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, message):
                    a.load_responses([path])

    def test_legacy_requires_exact_mapping_and_prompt_provenance(self):
        a = module()
        mapping = a.legacy_question_map()
        text, info = next(iter(mapping.items()))
        rows = []
        for mode, persona in [('baseline', 'baseline'), ('prompt-prepend', 'American')]:
            prefix = '' if mode == 'baseline' else 'Study persona'
            rows.append(dict(model='qwen', mode=mode, persona=persona, turn=info['source_turn'],
                             run_number=1, run_id=f'qwen/{mode}/{persona}/1/question-{info["source_turn"]}',
                             question=text, response='A response', timestamp='date', persona_prompt=prefix,
                             user_message=(prefix + '\n\n' if prefix else '') + text))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'old.csv'
            pd.DataFrame(rows).to_csv(path, index=False)
            got = a.load_responses([path])
            self.assertTrue(got.question_file_name.eq('questions_' + info['topic'] + '.txt').all())
            self.assertTrue(got.turn.eq(info['question_position']).all())
            rows[1]['user_message'] = text
            pd.DataFrame(rows).to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, 'prompt'):
                a.load_responses([path])

    def test_resolved_separation_and_protect_multi_turn_outputs(self):
        a = module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / 'out'
            output.mkdir()
            target = output / 'responses.csv'
            target.write_text('unchanged')
            link = root / 'link.csv'
            link.symlink_to(target)
            with self.assertRaisesRegex(ValueError, 'overlap'):
                a.main(['--csv', str(link), '--output-folder', str(output), '--replace-outputs'])
            with self.assertRaisesRegex(ValueError, 'multi-turn'):
                a.main(['--csv', str(link), '--output-folder', str(a.ROOT / 'analysis_outputs'),
                        '--replace-outputs'])
            self.assertEqual(target.read_text(), 'unchanged')

    def test_missing_baseline_fails_and_missing_run_is_reported(self):
        a = module()
        frame, vectors = current_rows()
        mask = ~((frame['mode'] == 'baseline') & (frame.turn == 2))
        with self.assertRaisesRegex(ValueError, 'baseline'):
            a.compute_centroids(frame[mask], vectors[mask])
        mask = ~((frame.run_number == 2) & (frame.turn == 2) & (frame.persona == 'American'))
        got = a.coverage_table(frame[mask])
        row = got[(got.model == 'qwen') & (got.topic == 'books') & (got.persona == 'American')
                  & (got['mode'] == 'prompt-prepend')].iloc[0]
        self.assertEqual(row.response_count, 3)
        self.assertEqual(row.missing_cell_count, 47)


class SingleTurnPlotTests(unittest.TestCase):
    def test_questions_are_grouped_bars_without_connecting_lines(self):
        import matplotlib.pyplot as plt
        from matplotlib.axes import Axes
        from matplotlib.figure import Figure
        a = module()
        frame, vectors = current_rows()
        scores = a.compute_centroids(frame, vectors)[1]
        figures = []
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(Axes, 'plot', side_effect=AssertionError('Independent questions must not be connected')), \
                patch.object(Figure, 'savefig', autospec=True, side_effect=lambda fig, *args, **kwargs: figures.append(fig)):
            plots = a.plot_centroids(scores, Path(temp))
        self.assertEqual(len(plots), 1)
        axis = figures[0].axes[0]
        self.assertEqual(axis.get_xlabel(), 'turns/questions')
        self.assertEqual(len(axis.patches), 8)  # two questions, two personas, two modes
        self.assertEqual(len(axis.collections), 0)  # no SD or uncertainty bands
        self.assertEqual(len(axis.lines), 1)  # baseline self-reference only
        self.assertTrue(all(text.get_text() for text in axis.get_xticklabels()))

    def test_model_persona_overview_weights_questions_equally_across_topics(self):
        a = module()
        frame, vectors = current_rows()
        scores = a.compute_centroids(frame, vectors)[1]
        # Add one question in another topic with a known cosine. Averages must
        # weight 3 questions equally, not average the 2 topic means equally.
        extra = scores[scores.turn == 1].copy()
        extra['topic'] = 'food'
        extra['question_file_name'] = 'questions_food.txt'
        extra['question_number'] = 'food_1'
        extra['question'] = 'Food question'
        extra.loc[extra['mode'] != 'baseline', 'centroid_similarity'] = 1.
        table = a.model_persona_overview(pd.concat([scores, extra], ignore_index=True))
        row = table[(table.persona == 'American') & (table['mode'] == 'prompt-prepend')].iloc[0]
        self.assertAlmostEqual(row.centroid_similarity, (2 * np.sqrt(.5) + 1) / 3)
        self.assertAlmostEqual(row.distance_from_baseline, 1 - row.centroid_similarity)
        self.assertEqual(row.question_count, 3)
        self.assertEqual(row.baseline_centroid_similarity, 1.)

    def test_model_persona_overview_plot_has_zero_reference_and_bar_values(self):
        from matplotlib.figure import Figure
        a = module()
        frame, vectors = current_rows()
        table = a.model_persona_overview(a.compute_centroids(frame, vectors)[1])
        figures = []
        with tempfile.TemporaryDirectory() as temp, patch.object(
                Figure, 'savefig', autospec=True, side_effect=lambda fig, *args, **kwargs: figures.append(fig)):
            a.plot_model_persona_overview(table, Path(temp))
        axis = figures[0].axes[0]
        np.testing.assert_allclose(sorted(p.get_height() for p in axis.patches),
                                   sorted(table.distance_from_baseline))
        self.assertEqual(axis.get_ylim()[0], 0.)
        self.assertEqual(len(axis.lines), 1)
        self.assertEqual(axis.lines[0].get_ydata(), [0., 0.])


if __name__ == '__main__':
    unittest.main()
