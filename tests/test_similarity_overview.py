"""Overview tables must preserve persona/model/topic and average only turns."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import pandas as pd


class OverviewTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'analysis/summarize_response_similarity.py'
        self.assertTrue(path.is_file(), 'Similarity overview export has not been implemented')
        spec = importlib.util.spec_from_file_location('similarity_overview', path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.rows = pd.DataFrame([
            dict(model=model, question_file_name='questions_books.txt', persona=persona,
                 mode=mode, turn=turn, mean_similarity=value, baseline_consistency=0.9)
            for model in ('qwen', 'gemma')
            for persona in ('American', 'Chinese')
            for mode, values in [('prompt-prepend', (0.2, 0.6)),
                                 ('prompt-prepend-once', (0.6, 1.0))]
            for turn, value in enumerate(values, 1)
        ])

    def test_table_keeps_each_model_topic_persona_and_averages_turns(self):
        table = self.module.overview_table(self.rows)
        self.assertEqual(len(table), 4)
        self.assertEqual(list(table.columns), ['model', 'topic', 'persona', 'baseline_consistency',
                                               'prompt-prepend', 'prompt-prepend-once'])
        self.assertEqual(set(table.persona), {'American', 'Chinese'})
        self.assertTrue(table.topic.eq('books').all())
        for value in table['prompt-prepend']:
            self.assertAlmostEqual(value, 0.4)
        for value in table['prompt-prepend-once']:
            self.assertAlmostEqual(value, 0.8)

    def test_duplicate_or_different_turn_coverage_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.module.overview_table(pd.concat([self.rows, self.rows.iloc[:1]]))
        with self.assertRaisesRegex(ValueError, 'same turns'):
            self.module.overview_table(self.rows.iloc[1:])

    def test_command_exports_both_tables_from_existing_summaries(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for method in ('average', 'pairing'):
                self.rows.to_csv(folder / f'{method}_summary.csv', index=False)
            self.assertEqual(self.module.main(['--analysis-folder', str(folder)]), 0)
            for method in ('average', 'pairing'):
                self.assertEqual(len(pd.read_csv(folder / f'{method}_overview.csv')), 4)
