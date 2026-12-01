"""Checks for matching real experiment rows without conflating repetitions."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis import multi_turn_response_analysis as analysis


def fixture_rows():
    rows = []
    for mode, persona in [('baseline', 'baseline'), ('prompt-prepend', 'American')]:
        for run in (1, 2):
            for turn in (1, 2):
                rows.append(dict(
                    model='gemma', mode=mode, persona=persona,
                    question_file_name='questions_books.txt', question_number=f'books_{turn}',
                    run_id=f'multi-turn/gemma/{mode}/books/{persona}/{run}',
                    run_number=run, turn=turn, question=f'Question {turn}',
                    user_message=f'Question {turn}', response=f'{persona} {run} {turn}',
                    timestamp='2026-11-28T00:00:00+00:00',
                ))
    return pd.DataFrame(rows)


class InputTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(callable(getattr(analysis, 'load_responses', None)),
                        'CSV loading has not been implemented')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def write(self, frame, name='responses.csv'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False)
        return path

    def test_recursive_discovery_uses_csv_columns_and_preserves_repeated_answers(self):
        frame = fixture_rows()
        frame['response'] = 'The same recommendation'
        self.write(frame[frame['mode'] == 'baseline'], 'nested/arbitrary.csv')
        self.write(frame[frame['mode'] != 'baseline'], 'uploaded once.csv')
        result = analysis.load_responses(analysis.discover_inputs(self.root))
        self.assertEqual(len(result), 8)
        self.assertEqual(result.response.nunique(), 1)
        self.assertEqual(result.source_file.nunique(), 2)

    def test_duplicate_file_and_identity_are_rejected(self):
        path = self.write(fixture_rows())
        with self.assertRaisesRegex(ValueError, 'Duplicate input'):
            analysis.load_responses([path, path])
        path = self.write(pd.concat([fixture_rows(), fixture_rows().iloc[:1]]))
        with self.assertRaisesRegex(ValueError, 'Duplicate response'):
            analysis.load_responses([path])

    def test_blank_response_invalid_mode_and_noninteger_run_are_rejected(self):
        for column, value, message in [('response', ' ', 'blank'),
                                       ('mode', 'surprise', 'mode'),
                                       ('run_number', 1.5, 'positive integer')]:
            with self.subTest(column=column):
                frame = fixture_rows().astype({column: object})
                frame.loc[0, column] = value
                with self.assertRaisesRegex(ValueError, message):
                    analysis.load_responses([self.write(frame)])

    def test_question_text_and_id_mismatches_and_missing_baselines_are_rejected(self):
        for column in ('question', 'question_number'):
            frame = fixture_rows()
            frame.loc[4, column] = 'changed'
            with self.subTest(column=column), self.assertRaisesRegex(ValueError, 'Question'):
                analysis.load_responses([self.write(frame)])
        frame = fixture_rows().iloc[4:]
        with self.assertRaisesRegex(ValueError, 'baseline'):
            analysis.load_responses([self.write(frame)])

    def test_single_turn_and_unsafe_model_names_are_rejected(self):
        for column, value, error in [('run_id', 'single-turn/gemma/1', 'multi-turn'),
                                     ('model', '../../elsewhere', 'filename-safe')]:
            frame = fixture_rows()
            frame.loc[0, column] = value
            with self.subTest(column=column), self.assertRaisesRegex(ValueError, error):
                analysis.load_responses([self.write(frame)])

    def test_embedded_nul_and_multiline_response_are_not_silently_truncated(self):
        frame = fixture_rows()
        frame.loc[0, 'response'] = 'first\x00second\nthird'
        result = analysis.load_responses([self.write(frame)])
        self.assertEqual(result.response.iloc[0], 'first\x00second\nthird')

    def test_incomplete_run_is_reported_without_discarding_rows(self):
        result = analysis.load_responses([self.write(fixture_rows().iloc[:-1])])
        coverage = analysis.coverage_table(result)
        row = coverage[coverage['mode'] == 'prompt-prepend'].iloc[0]
        self.assertEqual(row['response_count'], 3)
        self.assertEqual(row['complete_run_count'], 1)
        self.assertEqual(row['expected_turn_count'], 2)

    def test_uploaded_dataset_is_complete_and_aligns(self):
        root = Path(__file__).resolve().parents[1] / 'results'
        result = analysis.load_responses(analysis.discover_inputs(root))
        self.assertEqual(len(result), 4200)
        coverage = analysis.coverage_table(result)
        self.assertEqual(len(coverage), 84)
        self.assertTrue(coverage.complete_run_count.eq(5).all())
        self.assertTrue(coverage.expected_turn_count.eq(10).all())


class TinyTokenizer:
    def __call__(self, texts, **kwargs):
        return {'input_ids': [[0] * (len(text.split()) + 2) for text in texts]}


class TinyEncoder:
    """External encoder substitute; scoring, cache IO, and validation stay real."""
    tokenizer = TinyTokenizer()
    max_seq_length = 6
    prompts = {}
    default_prompt_name = None
    modality_config = {'text': {}}

    def __getitem__(self, index):
        return self

    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, **kwargs):
        return np.array([[len(text), 1] for text in texts], dtype=float)


class EmbeddingTests(unittest.TestCase):
    def setUp(self):
        from analysis import embeddings
        self.embeddings = embeddings
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)

    def embed(self, texts, revision='abc', encoder=None):
        with patch.object(self.embeddings, 'load_encoder',
                          return_value=(encoder or TinyEncoder(), {'revision': revision, 'model': 'tiny'})):
            return self.embeddings.embed_responses(texts, self.cache, 'tiny', revision, 2, 'cpu')

    def test_cache_reuses_exact_text_and_preserves_input_order(self):
        first, meta = self.embed(['short', 'a bit', 'short'])
        np.testing.assert_allclose(first[0], [5 / np.sqrt(26), 1 / np.sqrt(26)])
        np.testing.assert_array_equal(first[0], first[2])
        self.assertEqual(meta['cache_misses'], 2)
        second, meta = self.embed(['a bit', 'short'])
        np.testing.assert_array_equal(second, first[[1, 0]])
        self.assertEqual(meta['cache_misses'], 0)
        _, changed = self.embed(['short'], revision='def')
        self.assertEqual(changed['cache_misses'], 1)

    def test_overlength_text_is_rejected_before_silent_truncation(self):
        with self.assertRaisesRegex(ValueError, 'token.*limit|limit.*token'):
            self.embed(['one two three four five'])

    def test_invalid_cached_vector_is_rejected(self):
        self.embed(['short'])
        path = next(self.cache.rglob('*.npy'))
        np.save(path, np.array([np.nan, 0]))
        with self.assertRaisesRegex(ValueError, 'cache|vector'):
            self.embed(['short'])

    def test_hub_revision_does_not_depend_on_private_transformer_config(self):
        encoder = TinyEncoder()
        with patch('sentence_transformers.SentenceTransformer', return_value=encoder), \
                patch('huggingface_hub.model_info', return_value=SimpleNamespace(sha='a' * 40)):
            loaded, metadata = self.embeddings.load_encoder('tiny', None, 'cpu')
        self.assertIs(loaded, encoder)
        self.assertEqual(metadata['revision'], 'a' * 40)

    def test_pinned_hub_revision_works_without_online_metadata_lookup(self):
        with patch('sentence_transformers.SentenceTransformer', return_value=TinyEncoder()), \
                patch('huggingface_hub.model_info', side_effect=OSError('offline')):
            _, metadata = self.embeddings.load_encoder('tiny', 'b' * 40, 'cpu')
        self.assertEqual(metadata['revision'], 'b' * 40)

    def test_local_revision_rejects_changed_weights(self):
        with patch('sentence_transformers.SentenceTransformer', return_value=TinyEncoder()):
            (self.cache / 'weights.bin').write_bytes(b'weights')
            with self.assertRaisesRegex(ValueError, 'Local model revision'):
                self.embeddings.load_encoder(str(self.cache), 'local-sha256:wrong', 'cpu')

    def test_chat_template_encoder_is_rejected_before_incomplete_length_check(self):
        encoder = TinyEncoder()
        encoder.modality_config = {'message': {}}
        with patch('sentence_transformers.SentenceTransformer', return_value=encoder), \
                self.assertRaisesRegex(ValueError, 'plain-text|chat'):
            self.embeddings.load_encoder('tiny', 'b' * 40, 'cpu')



class PersistenceTests(unittest.TestCase):
    """Exercise the shared audited persistence path without obsolete estimators."""
    def setUp(self):
        from analysis import embeddings, csv_embeddings
        self.embeddings, self.csv_embeddings = embeddings, csv_embeddings
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / 'responses.csv'
        fixture_rows().to_csv(self.source, index=False)

    def run_embedding(self, model='tiny', revision='fixture', forbid_encoder=False):
        frame = analysis.load_responses([self.source])
        before = {str(self.source): self.embeddings.file_sha256(self.source)}
        with patch.object(self.embeddings, 'load_encoder',
                          return_value=(TinyEncoder(), {'revision': revision, 'model': model}),
                          side_effect=AssertionError('Stored vectors must avoid encoder loading')
                          if forbid_encoder else None):
            vectors, metadata = self.embeddings.embed_responses(
                frame.response.tolist(), self.root / 'cache', model,
                stored_vectors=frame.embedding_vector.tolist(),
                stored_metadata=frame.embedding_metadata.tolist())
        records = self.csv_embeddings.persist_embeddings(frame, vectors, metadata, before)
        return metadata, records

    def test_source_values_order_and_extra_columns_preserved_and_replay_reuses_vectors(self):
        frame = fixture_rows()
        frame['notes'] = 'quoted, value\nline two'
        frame.loc[0, 'response'] = 'a\x00b'
        frame.to_csv(self.source, index=False)
        before = pd.read_csv(self.source, dtype=str, keep_default_na=False, engine='python')
        self.run_embedding()
        after = pd.read_csv(self.source, dtype=str, keep_default_na=False, engine='python')
        pd.testing.assert_frame_equal(after[before.columns], before)
        metadata, records = self.run_embedding(forbid_encoder=True)
        self.assertEqual(metadata['stored_vector_hits'], 8)
        self.assertEqual(metadata['cache_misses'], 0)
        self.assertFalse(records[0]['enriched'])

    def test_changed_response_invalidates_only_its_stored_vector(self):
        self.run_embedding()
        frame = pd.read_csv(self.source, keep_default_na=False)
        frame.loc[0, 'response'] = 'changed'
        frame.to_csv(self.source, index=False)
        metadata, _ = self.run_embedding()
        self.assertEqual(metadata['stored_vector_hits'], 7)
        self.assertEqual(metadata['cache_misses'], 1)

    def test_requested_model_overrides_existing_configuration(self):
        self.run_embedding()
        metadata, _ = self.run_embedding(model='other', revision='other')
        self.assertEqual(metadata['stored_vector_hits'], 0)
        self.assertEqual(metadata['model'], 'other')

    def test_swapped_vector_cells_are_recovered_from_cache(self):
        frame = fixture_rows()
        frame.loc[0, 'response'] = 'a'
        frame.loc[1, 'response'] = 'longer'
        frame.to_csv(self.source, index=False)
        self.run_embedding()
        frame = pd.read_csv(self.source, keep_default_na=False)
        frame.loc[[0, 1], 'embedding_vector'] = frame.loc[[1, 0], 'embedding_vector'].to_numpy()
        frame.to_csv(self.source, index=False)
        metadata, _ = self.run_embedding()
        fixed = pd.read_csv(self.source, keep_default_na=False)
        np.testing.assert_allclose(json.loads(fixed.embedding_vector.iloc[0]), [2**-.5, 2**-.5])
        self.assertEqual(metadata['cache_misses'], 0)
        self.assertEqual(metadata['cache_hits'], 2)

    def test_concurrent_source_edit_is_preserved_and_enrichment_aborts(self):
        original_save = pd.DataFrame.to_csv
        changed = False

        def save_then_external_edit(frame, *args, **kwargs):
            nonlocal changed
            result = original_save(frame, *args, **kwargs)
            if hasattr(args[0], 'name') and str(args[0].name).endswith('.tmp') and not changed:
                changed = True
                source = pd.read_csv(self.source, dtype=str, keep_default_na=False)
                source.loc[0, 'question'] = 'External edit'
                original_save(source, self.source, index=False)
            return result

        with patch.object(pd.DataFrame, 'to_csv', new=save_then_external_edit), \
                self.assertRaisesRegex(ValueError, 'changed during embedding persistence'):
            self.run_embedding()
        saved = pd.read_csv(self.source, keep_default_na=False)
        self.assertEqual(saved.question.iloc[0], 'External edit')
        self.assertNotIn('embedding_vector', saved.columns)

    def test_response_vectors_normalized_and_invalid_norms_rejected(self):
        np.testing.assert_allclose(self.embeddings.normalize_vectors([[5, 0], [0, 3]]), [[1, 0], [0, 1]])
        for value in (0, np.nan, np.inf):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'vector'):
                self.embeddings.normalize_vectors([[value, value]])


if __name__ == '__main__':
    unittest.main()
