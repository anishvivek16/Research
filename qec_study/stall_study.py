"""Turn measured decoder calls into a simple gate-delay experiment.

Read main() first: load matching measurements -> sample for every gate ->
accumulate fractional cycles -> compare with zero delay -> write CSV.
This is a specified accounting model, not a hardware feedback simulator.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DECODERS = ['mwpm', 'bp-osd', 'union-find']


def whole_cycles(values):
    """A full accumulated cycle counts at equality; tiny roundoff is ignored."""
    return np.floor(np.asarray(values) + 1e-9).astype(np.int64)


def schedule(nodes, delays, mode='dag'):
    """delays[gate, trial] contains extra decoding time in logical cycles.

    Each non-barrier gate costs one ideal cycle. Decoder work is additional
    (there is no overlap). In DAG mode, a gate waits for all predecessors;
    independent branches have unlimited parallel decoder capacity. In serial
    mode, every operation follows the preceding operation in the source file.
    We carry the fractional time, rather than round each gate separately.
    """
    delays = np.asarray(delays, dtype=float)
    if mode not in {'dag', 'serial'}:
        raise ValueError('Schedule must be dag or serial')
    if delays.ndim != 2 or len(nodes) != delays.shape[0] or delays.shape[1] < 1:
        raise ValueError('Need a gate-by-trial delay matrix')
    if not np.all(np.isfinite(delays)) or np.any(delays < 0):
        raise ValueError('Delays must be finite and nonnegative')
    finish = np.zeros_like(delays)
    ideal = np.zeros(len(nodes), dtype=np.int64)
    for i, node in enumerate(nodes):
        if node['id'] != i or any(p >= i or p < 0 for p in node['predecessors']):
            raise ValueError('DAG nodes must be in topological ID order')
        parents = [i-1] if mode == 'serial' and i else node['predecessors']
        cost = node['unit_duration']
        if cost not in (0, 1):
            raise ValueError('Only zero-cost barriers and unit operations supported')
        if not cost and np.any(delays[i]):
            raise ValueError('Barriers do not receive decode jobs')
        ready = np.max(finish[parents], axis=0) if parents else 0.
        ideal[i] = (max(ideal[parents]) if parents else 0) + cost
        finish[i] = ready + cost + delays[i]
    exact = np.max(finish, axis=0) if len(nodes) else np.zeros(delays.shape[1])
    baseline = int(max(ideal, default=0))
    # B discards the final sub-cycle remainder, as requested. 'exact' retains it
    # so users can also inspect continuous time or conservative ceiling counts.
    delayed = whole_cycles(exact)
    return baseline, delayed, exact


def latency_pool(records, decoder, distance, rounds, noise, code):
    """Never substitute a different distance or mix physical configurations."""
    rows = [r for r in records if r['decoder'] == decoder
            and r['distance'] == distance and r['rounds'] == rounds
            and math.isclose(r['noise'], noise, rel_tol=0, abs_tol=1e-12)
            and r['geometry_key'].startswith(code + '_')]
    if not rows:
        raise ValueError(f'No matching measured inputs for {decoder}, d={distance}, rounds={rounds}')
    times = np.array([r['decode_us'] for r in rows], dtype=float)
    if not np.all(np.isfinite(times)) or np.any(times < 0):
        raise ValueError('Invalid measured latency')
    return times, rows


def save_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--samples', type=Path, default=ROOT/'results/stall_latency_d15/samples.json')
    p.add_argument('--dags', type=Path, default=ROOT/'results/benchmark_dags')
    p.add_argument('--out', type=Path, default=ROOT/'results/stall_study')
    p.add_argument('--code', default='surface-z', choices=['surface-z','surface-x','repetition'])
    p.add_argument('--distance', type=int, default=15)
    p.add_argument('--rounds', type=int, default=15)
    p.add_argument('--noise', type=float, default=.001)
    p.add_argument('--round-us', type=float, default=1.)
    p.add_argument('--trials', type=int, default=200)
    p.add_argument('--seed', type=int, default=20261109)
    args = p.parse_args()
    if args.distance < 3 or args.distance % 2 == 0 or args.rounds < 1 or args.trials < 1:
        p.error('Use an odd distance >=3 and positive rounds/trials')
    if not math.isfinite(args.round_us) or args.round_us <= 0 or not 0 <= args.noise <= 1 or args.seed < 0:
        p.error('Invalid round duration, noise or seed')
    args.out.mkdir(parents=True, exist_ok=True)
    records = json.loads(args.samples.read_text())['records']
    pools, input_stats = {}, []
    for decoder in DECODERS:
        times, rows = latency_pool(records, decoder, args.distance, args.rounds, args.noise, args.code)
        pools[decoder] = np.sort(times)
        input_stats.append(dict(decoder=decoder, samples=len(rows), median_us=float(np.median(times)),
            p95_us=float(np.percentile(times,95)), p99_us=float(np.percentile(times,99)),
            mean_us=float(np.mean(times)), max_observed_us=float(np.max(times)),
            failures=sum(r['decoder_failure'] for r in rows)))
    all_runs, summaries = [], []
    manifest = dict(parameters={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()},
        numpy=np.__version__, samples_sha256=hashlib.sha256(args.samples.read_bytes()).hexdigest(),
        empirical_inputs=input_stats, dag_sources=[],
        model='one-cycle gates + non-overlapping decode overhead; full-cycle floor accounting; unlimited DAG parallelism')
    metadata_path = args.samples.parent/'metadata.json'
    if metadata_path.exists():
        manifest['measurement_metadata'] = json.loads(metadata_path.read_text())
    paths = sorted(args.dags.glob('*/dag.json'))
    if not paths:
        raise ValueError('No exported DAGs found')
    trace_path = args.out/'gate_trace.csv'
    with trace_path.open('w', newline='', encoding='utf-8') as f:
        trace_fields = ['benchmark','decoder','gate_id','gate','latency_us','delay_cycles',
                        'serial_accumulated_delay','serial_new_stalls','serial_remainder']
        trace = csv.DictWriter(f, fieldnames=trace_fields)
        trace.writeheader()
        for path in paths:
            data = json.loads(path.read_text())
            nodes, name = data['nodes'], data['summary']['name']
            manifest['dag_sources'].append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            # Reinitializing to the same seed gives each decoder the same ranks.
            # Distinct benchmark streams avoid reusing an identical prefix.
            benchmark_seed = args.seed + int(hashlib.sha256(name.encode()).hexdigest()[:8],16)
            for decoder in DECODERS:
                rng = np.random.default_rng(benchmark_seed)
                pool = pools[decoder]
                delays = pool[rng.integers(len(pool),size=(len(nodes),args.trials))] / (args.distance*args.round_us)
                for i, node in enumerate(nodes):
                    if not node['unit_duration']:
                        delays[i] = 0.
                accumulated = 0.
                for node, y in zip(nodes, delays[:,0]):
                    before = int(whole_cycles(accumulated))
                    accumulated += float(y)
                    after = int(whole_cycles(accumulated))
                    trace.writerow(dict(benchmark=name,decoder=decoder,gate_id=node['id'],gate=node['gate'],
                        latency_us=float(y)*args.distance*args.round_us,delay_cycles=float(y),
                        serial_accumulated_delay=accumulated,serial_new_stalls=after-before,
                        serial_remainder=max(0.,accumulated-after)))
                for mode in ['dag','serial']:
                    ideal, delayed, exact = schedule(nodes, delays, mode)
                    if ideal == 0:
                        raise ValueError('Empty circuit cannot have a slowdown ratio')
                    stalls = delayed-ideal
                    for trial, (b, e) in enumerate(zip(delayed, exact)):
                        all_runs.append(dict(benchmark=name,decoder=decoder,schedule=mode,trial=trial,
                            ideal_cycles_A=ideal,delayed_cycles_B=int(b),stall_cycles=int(b)-ideal,
                            slowdown=float(b)/ideal,continuous_cycles=float(e),
                            ceiling_cycles=int(np.ceil(e-1e-9)),final_fraction=max(0.,float(e)-int(b))))
                    summaries.append(dict(benchmark=name,decoder=decoder,schedule=mode,trials=args.trials,
                        ideal_cycles_A=ideal,delayed_median_B=float(np.median(delayed)),
                        delayed_p05_B=float(np.percentile(delayed,5)),delayed_p95_B=float(np.percentile(delayed,95)),
                        stall_median=float(np.median(stalls)),slowdown_median=float(np.median(delayed/ideal)),
                        slowdown_p05=float(np.percentile(delayed/ideal,5)),slowdown_p95=float(np.percentile(delayed/ideal,95))))
                print(f'{name} / {decoder}: {args.trials} runs per schedule',flush=True)
    save_csv(args.out/'runs.csv', all_runs)
    save_csv(args.out/'summary.csv', summaries)
    save_csv(args.out/'latency_inputs.csv', input_stats)
    (args.out/'manifest.json').write_text(json.dumps(manifest,indent=2))


if __name__ == '__main__':
    main()
