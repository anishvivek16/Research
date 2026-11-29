"""Collect one timed decode per decoder per simulated memory shot, in shards."""
import argparse
import csv
import hashlib
import json
import platform
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np

from decoder_adapters import ALL_DECODERS, make_decoder
from latency_study import failure_interval, make_circuit


def measure_shard(circuit, decoders, shots, seed, offset):
    sampler = circuit.compile_detector_sampler(seed=seed)
    syndromes, truth = sampler.sample(shots=shots, separate_observables=True)
    count = len(decoders)
    latency_ns = np.empty((shots, count), dtype=np.int64)
    predicted = np.empty((shots, count, circuit.num_observables), dtype=bool)
    explained = np.empty((shots, count), dtype=bool)
    fallback = np.zeros((shots, count), dtype=bool)
    for shot, syndrome in enumerate(syndromes):
        for position in range(count):
            column = (offset + shot + position) % count
            decoder = decoders[column]
            start = time.perf_counter_ns()
            prediction = decoder.decode(syndrome)
            latency_ns[shot, column] = time.perf_counter_ns() - start
            predicted[shot, column] = prediction
            diagnostics = decoder.inspect(syndrome, prediction, details=False)
            explained[shot, column] = diagnostics['syndrome_explained']
            fallback[shot, column] = diagnostics['fallback_used'] is True
    if np.any(latency_ns <= 0):
        raise RuntimeError('Clock returned a nonpositive decode duration')
    return dict(syndromes_packed=np.packbits(syndromes, axis=1, bitorder='little'),
                actual=truth, predicted=predicted, latency_ns=latency_ns,
                syndrome_explained=explained, fallback=fallback)


def summarize_shards(paths, output, distance, round_us):
    columns = {key: [] for key in ('latency_ns', 'logical_failure',
                                   'syndrome_explained', 'fallback')}
    for path in paths:
        with np.load(path, allow_pickle=False) as shard:
            columns['logical_failure'].append(
                np.any(shard['predicted'] != shard['actual'][:, None, :], axis=2))
            for key in ('latency_ns', 'syndrome_explained', 'fallback'):
                columns[key].append(shard[key])
    arrays = {key: np.concatenate(parts) for key, parts in columns.items()}
    rows = []
    for column, name in enumerate(ALL_DECODERS):
        times = arrays['latency_ns'][:, column] / 1000
        logical = arrays['logical_failure'][:, column]
        syndrome = ~arrays['syndrome_explained'][:, column]
        failures = int(np.count_nonzero(logical | syndrome))
        low, high = failure_interval(failures, len(times))
        median, p95, p99 = np.percentile(times, [50, 95, 99])
        logical_cycle_us = distance * round_us
        rows.append(dict(decoder=name, shots=len(times), failures=failures,
                         logical_failures=int(logical.sum()), syndrome_failures=int(syndrome.sum()),
                         failure_ci95_low=low, failure_ci95_high=high,
                         fallback_fraction=arrays['fallback'][:, column].mean(),
                         mean_us=times.mean(), median_us=median, p95_us=p95, p99_us=p99,
                         max_observed_us=times.max(), assumed_logical_cycle_us=logical_cycle_us,
                         median_logical_cycles=median / logical_cycle_us,
                         p95_logical_cycles=p95 / logical_cycle_us,
                         p99_logical_cycles=p99 / logical_cycle_us,
                         fraction_over_two_steps=(times > 2 * logical_cycle_us).mean()))
    with (output / 'summary.csv').open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    plot_latencies(arrays['latency_ns'] / 1000, output, distance)


def plot_latencies(latencies_us, output, distance):
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11, 7), layout='constrained')
    axes = figure.subplots(2, 2).ravel()
    cdf = axes[0]
    low, high = latencies_us.min(), latencies_us.max()
    if low == high:
        low, high = low * .95, high * 1.05
    bins = np.geomspace(low, np.nextafter(high, np.inf), 41)
    for column, (name, axis) in enumerate(zip(ALL_DECODERS, axes[1:])):
        times = latencies_us[:, column]
        values, counts = np.unique(times, return_counts=True)
        cdf.step(values, np.cumsum(counts) / len(times), where='post', label=name)
        axis.hist(times, bins=bins)
        axis.set(title=name, ylabel='Samples')
        axis.set_yscale('log')
    cdf.set(title='Empirical latency CDF', ylabel='Fraction returned')
    cdf.legend()
    for axis in axes:
        axis.set(xscale='log', xlim=(low, high), xlabel='Decode latency (µs)')
    figure.suptitle(f'Rotated surface-code Z memory, d={distance}, {len(latencies_us):,} shots per decoder')
    figure.savefig(output / 'latencies.png', dpi=150)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots', type=int, default=1_000_000, help='Total shared shots')
    parser.add_argument('--distance', type=int, choices=[7, 9, 10, 15], default=7)
    parser.add_argument('--batch-size', type=int, default=1000)
    parser.add_argument('--round-us', type=float, default=1.0,
                        help='Assumed duration of one syndrome-extraction round in microseconds')
    parser.add_argument('--seed', type=int, default=2026112900)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.shots < 1 or args.batch_size < 1:
        parser.error('Shots and batch size must be positive')
    if not np.isfinite(args.distance * args.round_us) or args.round_us <= 0:
        parser.error('Round and logical cycle durations must be finite and positive')
    batches = (args.shots + args.batch_size - 1) // args.batch_size
    if not 0 <= args.seed < 2**64 - batches:
        parser.error('Seed range must leave room for all shards and a separate warmup')

    circuit = make_circuit('surface-z', args.distance, args.distance, .001)
    circuit_text = str(circuit)
    model = circuit.detector_error_model(decompose_errors=True)
    decoders = [make_decoder(name, model, 30) for name in ALL_DECODERS]
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'circuit.stim').write_text(circuit_text, encoding='utf-8', newline='\n')
    metadata = dict(
        code='surface-z', distance=args.distance, rounds=args.distance, noise=.001,
        shots=args.shots, batch_size=args.batch_size, first_seed=args.seed,
        detector_bits=circuit.num_detectors, observable_bits=circuit.num_observables,
        syndrome_bit_order='little', decoders=ALL_DECODERS, bp_iterations=30,
        qec_round_us=args.round_us, assumed_logical_cycle_us=args.distance * args.round_us,
        python=platform.python_version(), platform=platform.platform(),
        processor=platform.processor(), packages={name: version(name) for name in
                                                ('stim', 'pymatching', 'ldpc', 'numpy', 'scipy')},
        circuit_sha256=hashlib.sha256(circuit_text.encode()).hexdigest(),
        source_sha256={path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in (Path(__file__), Path(__file__).with_name('latency_study.py'),
                                    Path(__file__).with_name('decoder_adapters.py'))})
    (args.out / 'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(f'd={args.distance}, {circuit.num_detectors} detector bits, {args.shots:,} shots', flush=True)
    warmup = circuit.compile_detector_sampler(seed=args.seed + batches).sample(20)
    for decoder in decoders:
        for syndrome in warmup:
            decoder.decode(syndrome)

    paths = []
    start = time.perf_counter()
    for index, offset in enumerate(range(0, args.shots, args.batch_size)):
        count = min(args.shots - offset, args.batch_size)
        data = measure_shard(circuit, decoders, count, args.seed + index, offset)
        path = args.out / f'shots_{offset:09d}.npz'
        pending = path.with_suffix('.partial')
        with pending.open('wb') as file:
            np.savez_compressed(file, **data, seed=args.seed + index, offset=offset)
        pending.replace(path)
        paths.append(path)
        print(f'{offset + count:,}/{args.shots:,} shots in {time.perf_counter() - start:.1f}s',
              flush=True)
    summarize_shards(paths, args.out, args.distance, args.round_us)
    (args.out / 'COMPLETE').write_text(f'{args.shots}\n', encoding='ascii')


if __name__ == '__main__':
    main()
