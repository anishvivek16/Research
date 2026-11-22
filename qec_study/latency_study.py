"""Run the decoder experiment and turn its results into the PI's probability plot.

Start reading at main() near the bottom. It follows this order:
    choose settings -> build circuit -> sample and time -> summarize -> save graphs.

The actual timing happens in measure_inputs(). The probability curve is built in
cumulative_probability(). Decoder-specific details live in decoder_adapters.py.
See STUDY_GUIDE.md for commands and the assumptions behind this experiment.
"""
# argparse reads the options I type after the script name.
# csv/json save results, platform records the computer, and time measures latency.
# Path builds file paths without joining Windows backslashes by hand.
import argparse
import csv
import json
import platform
import time
from pathlib import Path

import numpy as np

import pymatching
import stim
from decoder_adapters import ALL_DECODERS, make_decoder


# 1. THE CODES AND DECODERS WE CAN TRY
# These are memory experiments: repeatedly check a stored logical state for errors.
# X and Z choose which logical observable the surface-code experiment tests.
CODES = {
    'surface-z': 'surface_code:rotated_memory_z',
    'surface-x': 'surface_code:rotated_memory_x',
    'repetition': 'repetition_code:memory',
}
DECODERS = ALL_DECODERS
# The decoder is a separate choice from the QEC code. I compare several decoders
# on each fixed circuit configuration rather than giving each a different task.


def cumulative_probability(times):
    """At each observed time t, return the fraction of samples finished by t."""
    # Example: times [2, 2, 5, 8] become:
    #   t = 2 -> 2/4 finished; t = 5 -> 3/4; t = 8 -> 4/4.
    # np.unique sorts the times and counts ties. cumsum adds those counts as we
    # move to the right. This is why the curve rises and eventually reaches 1.
    times, counts = np.unique(times, return_counts=True)
    # .tolist() converts NumPy arrays to regular lists that JSON can save.
    return times.tolist(), (np.cumsum(counts) / counts.sum()).tolist()


def failure_interval(failures, samples):
    """95% Wilson interval; zero observed failures still has a nonzero upper bound."""
    # This describes uncertainty in the FAILURE RATE, not in the timing curve.
    # It prevents us from claiming a perfect decoder just because a small run
    # happened to contain no failures. 1.96 sets an approximate 95% interval.
    z = 1.96
    rate = failures / samples
    # The next lines are the Wilson-interval formula. I use this standard formula
    # rather than treating my measured failure rate as the exact true rate.
    denominator = 1 + z*z/samples
    center = (rate + z*z/(2*samples)) / denominator
    radius = z*np.sqrt(rate*(1-rate)/samples + z*z/(4*samples*samples)) / denominator
    return max(0., center-radius), min(1., center+radius)


def make_circuit(code, distance, rounds, noise):
    """Ask Stim to construct the noisy circuit we want to study."""
    # distance controls the size/protection of the code; rounds controls how long
    # we keep measuring it. The same noise parameter configures four channels;
    # it is not the probability that the entire experiment fails.
    return stim.Circuit.generated(
        CODES[code], distance=distance, rounds=rounds,
        after_clifford_depolarization=noise,
        before_round_data_depolarization=noise,
        before_measure_flip_probability=noise,
        after_reset_flip_probability=noise,
    )


def measure_inputs(circuit, shots, seed, decoder_names, max_bp_iterations=30):
    """Every decoder receives exactly the same sampled physical inputs."""
    # 2. PREPARE THE INPUTS BEFORE STARTING ANY TIMERS
    # error_model: what detector/logical effects the circuit's errors can have.
    # inputs: one binary detection-event vector per shot (a row for each trial).
    # truth: the simulated logical flips, used ONLY to grade decoder answers.
    # The decoder sees inputs and the error model; it never receives truth.
    error_model = circuit.detector_error_model(decompose_errors=True)
    # decompose_errors requests graphlike decomposition hints for matching;
    # it does not remove the connection between parts of a joint error mechanism.
    inputs, truth = circuit.compile_detector_sampler(seed=seed).sample(
        shots=shots, separate_observables=True)
    decoders = {
        name: make_decoder(name,error_model,max_bp_iterations)
        for name in decoder_names
    }
    # Give each decoder a short practice run so startup effects are less dominant.
    # This warmup uses separately generated samples and does not enter the plots.
    warmup = circuit.compile_detector_sampler(seed=(seed+1) % 2**64).sample(20)
    for name, decoder in decoders.items():
        for syndrome in warmup:
            decoder.decode(syndrome)

    records = []
    predictions = {name: [] for name in decoder_names}
    # records collects the rows I will graph. predictions keeps each decoder's
    # answers in input order so I can independently check them afterward.
    # 3. TIME EACH ANSWER, THEN CHECK IT
    for shot, syndrome in enumerate(inputs):
        # enumerate supplies both the row number (shot) and its bits (syndrome).
        # Rotate order to reduce systematic first/second-decoder ordering bias.
        order = decoder_names[shot % len(decoder_names):] + decoder_names[:shot % len(decoder_names)]
        for name in order:
            decoder = decoders[name]
            # Exactly ONE timed call per sample/mode: keep timing tails visible.
            start = time.perf_counter_ns()
            prediction = decoder.decode(syndrome)
            # The timer gives nanoseconds; divide by 1,000 to get microseconds.
            # Everything inside decode(), including its Python adapter, is timed.
            elapsed_us = (time.perf_counter_ns() - start) / 1000
            predictions[name].append(prediction.copy())

            # Stop timing BEFORE grading the answer or extracting its correction.
            # explained syndrome: does the correction reproduce the input bits?
            # logical failure: does the predicted logical flip disagree with truth?
            # Those checks are different: a correction can pass one and fail the other.
            diagnostics = decoder.inspect(syndrome,prediction)
            logical_failure = bool(np.any(prediction != truth[shot]))
            # np.any asks whether at least one predicted logical bit is wrong.
            records.append(dict(
                decoder=name, seed=seed, shot=shot,
                active_detectors=np.flatnonzero(syndrome).tolist(),
                # flatnonzero gives the locations of the 1 bits; sum counts them.
                event_count=int(syndrome.sum()), decode_us=elapsed_us,
                predicted=prediction.tolist(), actual=truth[shot].astype(int).tolist(),
                logical_failure=logical_failure,
                # Count either kind of bad answer as a failed sample. A fast BP
                # answer that leaves the syndrome unresolved is not a success.
                decoder_failure=logical_failure or not diagnostics['syndrome_explained'],
                **diagnostics,
                # ** adds the named fields returned by inspect(), including
                # syndrome consistency and any BP fallback information.
            ))
    for name, decoder in decoders.items():
        # An untimed cross-check: batch decoding for matching, replay for LDPC.
        decoder.check_repeated_predictions(inputs,predictions[name])
    return records, inputs, truth


def summarize(records, round_us):
    """Make one results-table row per decoder AND physical configuration."""
    # 4. REDUCE THOUSANDS OF OBSERVATIONS TO USEFUL STATISTICS
    # Never combine different distances/noise levels into one accuracy number.
    summaries = []
    for group in sorted({r['group'] for r in records}):
        # Each group is one physical configuration PLUS one decoder. The set {...}
        # removes repeated group names; sorted() gives a stable display order.
        rows = [r for r in records if r['group'] == group]
        times = np.array([r['decode_us'] for r in rows])
        failures = sum(r['decoder_failure'] for r in rows)
        step_us = rows[0]['distance'] * round_us
        # This is an assumed architectural time unit, not a gate we timed.
        # p99 below means 99% of observed calls were no slower than this value.
        # max_observed_us is the slowest sample, not a proven worst-case bound.
        low, high = failure_interval(failures, len(rows))
        summaries.append(dict(group=group, shots=len(rows), failures=failures,
            logical_failures=sum(r['logical_failure'] for r in rows),
            syndrome_failures=sum(not r['syndrome_explained'] for r in rows),
            fallback_fraction=sum(r['fallback_used'] is True for r in rows)/len(rows),
            failure_rate=failures/len(rows), failure_ci95_low=low, failure_ci95_high=high,
            mean_us=float(times.mean()), median_us=float(np.median(times)),
            p95_us=float(np.percentile(times,95)), p99_us=float(np.percentile(times,99)),
            max_observed_us=float(times.max()), assumed_step_us=step_us,
            fraction_over_two_steps=float(np.mean(times > 2*step_us))))
    return summaries


def write_report(records, geometry, summaries, folder):
    # Report presentation is separate from simulation and timing.
    from report_view import write_readable_report
    write_readable_report(records, geometry, summaries, folder)


def main():
    """Entry point: read settings, run the sweep, and save reproducible outputs."""
    # 6. READ SETTINGS FROM THE COMMAND YOU TYPE
    # Example: --distances 3 5 --shots 500 --noise 0.001 0.003
    # shots is PER seed PER physical configuration. Every decoder sees those shots.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--code',choices=CODES,default='surface-z')
    # A command-line option overrides its default. nargs='+' means I can enter
    # several values, for example --distances 3 5 7.
    parser.add_argument('--decoders',choices=DECODERS,nargs='+',default=DECODERS)
    parser.add_argument('--distances',type=int,nargs='+',default=[3,5,7])
    parser.add_argument('--noise',type=float,nargs='+',default=[.001])
    parser.add_argument('--shots',type=int,default=1000,help='Per configuration per seed')
    parser.add_argument('--bp-iterations',type=int,default=30,help='Maximum BP iterations; hybrids then use fallback')
    parser.add_argument('--seeds',type=int,nargs='+',default=[42,43])
    parser.add_argument('--rounds',type=int,help='Omit to use rounds = distance')
    parser.add_argument('--qec-round-us',type=float,default=1.)
    parser.add_argument('--out',type=Path,default=Path(__file__).resolve().parent.parent/'results'/'study')
    args = parser.parse_args()
    # --shots 500 means 500 inputs for EACH seed and EACH physical configuration.
    # With two seeds, each decoder sees 1,000 inputs per configuration.
    # Catch invalid settings before spending time generating and decoding inputs.
    if any(d<3 or d%2==0 for d in args.distances):
        parser.error('Distances must be odd and >= 3')
    if args.shots<1 or args.bp_iterations<1 or (args.rounds is not None and args.rounds<1):
        parser.error('Shots, BP iterations and rounds must be positive')
    if any(not np.isfinite(p) or not 0<=p<=1 for p in args.noise):
        parser.error('Noise values must be finite and in [0,1]')
    if not np.isfinite(args.qec_round_us) or args.qec_round_us<=0:
        parser.error('QEC round duration must be finite and positive')
    for values in [args.seeds,args.distances,args.noise,args.decoders]:
        if len(values)!=len(set(values)):
            parser.error('Duplicate sweep values are not allowed')
    if any(s<0 or s>=2**64 for s in args.seeds):
        parser.error('Seeds must be in [0, 2**64)')
    args.out.mkdir(parents=True,exist_ok=True)
    records, geometry = [], {}
    # 7. REPEAT THE EXPERIMENT FOR EACH CHOSEN DISTANCE, NOISE LEVEL, AND SEED
    # When --rounds is omitted, rounds=distance gives a consistent scaling study.
    for distance in args.distances:
        rounds = args.rounds if args.rounds is not None else distance
        for noise in args.noise:
            key = f'{args.code}_d{distance}_r{rounds}_p{noise:g}'
            # surface-z_d5_r5_p0.001 means surface-code Z memory, distance 5,
            # five check rounds, noise parameter 0.001 (0.1%).
            circuit = make_circuit(args.code,distance,rounds,noise)
            geometry[key] = circuit.get_detector_coordinates()
            (args.out/f'{key}.stim').write_text(str(circuit))
            # Save the circuit and mechanism map so a correction ID can be traced
            # back to its detector/logical effect after the experiment finishes.
            from decoder_adapters import error_model_matrices
            _,_,_,mechanisms = error_model_matrices(circuit.detector_error_model(decompose_errors=True))
            (args.out/f'{key}_mechanisms.json').write_text(json.dumps(mechanisms))
            for seed in args.seeds:
                # A seed controls simulated inputs, not CPU timing. Timings can
                # change between sessions because the computer's workload changes.
                rows, inputs, truth = measure_inputs(circuit,args.shots,seed,args.decoders,args.bp_iterations)
                np.savez_compressed(args.out/f'{key}_seed{seed}.npz',syndromes=inputs,actual=truth)
                # Label every answer with its configuration. This lets the report
                # compare decoders on the same task rather than mixing workloads.
                for r in rows:
                    r.update(group=f'{key} / {r["decoder"]}',geometry_key=key,
                        distance=distance,rounds=rounds,noise=noise,
                        assumed_logical_steps=r['decode_us']/(distance*args.qec_round_us))
                records.extend(rows)
                print(f'{key}, seed {seed}: {len(rows)} decode calls checked',flush=True)
    summaries = summarize(records,args.qec_round_us)
    # 8. SAVE THE EVIDENCE, NOT JUST A PICTURE
    # CSV = compact statistics. JSON = individual answers. NPZ = binary inputs.
    # Metadata captures software versions/settings; timings still vary by session.
    with (args.out/'summary.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    with (args.out/'samples.json').open('w') as f:
        json.dump(dict(records=records,geometry=geometry),f)
    metadata = dict(python=platform.python_version(),platform=platform.platform(),processor=platform.processor(),
        stim=stim.__version__,pymatching=pymatching.__version__,
        timer='perf_counter_ns; one decode call per sample/mode after warmup',
        parameters={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()})
    from importlib.metadata import version
    metadata['ldpc'] = version('ldpc')
    metadata['clock'] = dict(name='perf_counter',resolution_seconds=time.get_clock_info('perf_counter').resolution,
                            monotonic=time.get_clock_info('perf_counter').monotonic)
    metadata['measurement_scope'] = 'Whole finite syndrome block; Python adapter and logical projection included; acquisition, transport, queues and feedforward excluded'
    metadata['ldpc_parameters'] = dict(bp_method='minimum_sum',ms_scaling_factor=.625,
        schedule='parallel',omp_thread_count=1,osd_method='OSD_0',osd_order=0,
        union_find_method='inversion',max_bp_iterations=args.bp_iterations)
    (args.out/'metadata.json').write_text(json.dumps(metadata,indent=2))
    write_report(records,geometry,summaries,args.out)
    print(f'Report: {(args.out/"latency_report.html").resolve()}')


if __name__=='__main__':
    # Run the sweep when launched as a script, but not when imported by tests.
    main()
