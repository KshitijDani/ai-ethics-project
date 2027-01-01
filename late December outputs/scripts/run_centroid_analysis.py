"""Run the centroid analysis of the late December experiment."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import embeddings
from analysis.multi_turn_response_analysis import discover_inputs, load_responses
from analysis.multi_turn_response_analysis_centroid import validate_condition_coverage

MODEL = 'sentence-transformers/all-mpnet-base-v2'
REVISION = 'e8c3b32edf5434bc2275fc9bab85f82640a19130'
ENCODER_LIMIT = 384


def embed_parts(parts, args, device):
    raw, metadata = embeddings.embed_responses(
        parts, ROOT / '.cache' / 'response_embeddings',
        MODEL, revision=REVISION, device=device, batch_size=args.batch_size,
    )
    metadata.pop('token_counts')
    metadata.pop('cache_directory', None)
    return dict(zip(parts, raw)), metadata


def embed_frame(frame, args):
    """Reuse the encoder/cache and cover long texts with token-weighted chunks."""
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    texts = list(dict.fromkeys(frame.response))
    encoded = tokenizer(texts, add_special_tokens=False, truncation=False,
                        return_offsets_mapping=True, verbose=False)
    parts_by_text, part_lengths = {}, {}
    original_lengths = {}
    special_tokens = tokenizer.num_special_tokens_to_add(pair=False)
    for text, offsets in zip(texts, encoded['offset_mapping']):
        length = len(offsets)
        original_lengths[text] = length + special_tokens
        if original_lengths[text] <= ENCODER_LIMIT:
            parts = [(text, length)]
        else:
            # Leave headroom for wordpiece changes when a chunk is retokenized.
            edges = [0, *range(350, length, 350), length]
            parts = []
            for start, end in zip(edges, edges[1:]):
                first_char = 0 if start == 0 else offsets[start][0]
                last_char = len(text) if end == length else offsets[end][0]
                parts.append((text[first_char:last_char], end - start))
        parts_by_text[text] = parts
        part_lengths.update(parts)

    ordered_parts = sorted(part_lengths, key=part_lengths.get)
    if args.device == 'mps+cpu':
        import torch

        torch.set_num_threads(6)
        split = max(1, round(.72 * len(ordered_parts)))
        batches = {'mps': ordered_parts[:split], 'cpu': ordered_parts[split:]}
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {device: pool.submit(embed_parts, parts, args, device)
                    for device, parts in batches.items() if parts}
            result = {device: job.result() for device, job in jobs.items()}
        part_vectors = {part: vector for values, _ in result.values() for part, vector in values.items()}
        metadata = {'model': MODEL, 'revision': REVISION, 'device': args.device,
                    'device_metadata': {device: details for device, (_, details) in result.items()}}
    else:
        part_vectors, metadata = embed_parts(ordered_parts, args, args.device)
    vectors = {}
    for text, parts in parts_by_text.items():
        if len(parts) == 1:
            vectors[text] = part_vectors[text]
        else:
            chunks, counts = zip(*parts)
            average = np.average([part_vectors[chunk] for chunk in chunks], axis=0, weights=counts)
            vectors[text] = average / np.linalg.norm(average)
    metadata.update(
        long_response_method='Token-weighted mean of normalized contiguous 350-token chunk embeddings, L2-renormalized',
        chunked_response_count=sum(original_lengths[text] > ENCODER_LIMIT for text in frame.response),
        maximum_original_response_tokens=max(original_lengths.values()),
    )
    return np.stack([vectors[text] for text in frame.response]), metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', default='cpu',
                        help='Encoder device, e.g. cpu, mps, cuda or mps+cpu')
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--bootstrap-draws', type=int, default=10_000)
    parser.add_argument('--seed', type=int, default=20261231)
    args = parser.parse_args()
    if args.bootstrap_draws < 2:
        parser.error('--bootstrap-draws must be at least 2')

    paths = discover_inputs(EXPERIMENT / 'data')
    hashes = {path: embeddings.file_sha256(path) for path in paths}
    frame = load_responses(paths)
    validate_condition_coverage(frame)
    vectors, metadata = embed_frame(frame, args)
    from centroid_report import write_report

    write_report(EXPERIMENT, frame, vectors, metadata, hashes, args.bootstrap_draws, args.seed)


if __name__ == '__main__':
    main()
