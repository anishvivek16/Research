r"""A readable, single-configuration version of the decoder experiment.

Run: .\.venv\Scripts\python.exe simple_benchmark.py
"""

import csv
import time
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pymatching
import stim


# 1. CHOOSE THE EXPERIMENT SETTINGS.
# Change these numbers to try a different experiment.
CODE_DISTANCE = 5           # Larger distance means a larger protected code.
MEASUREMENT_ROUNDS = 10     # How many rounds of error checking to simulate.
NOISE_PROBABILITY = 0.003   # Noise parameter for the channels specified below.
NUMBER_OF_SAMPLES = 1000    # Each sample is one full experiment's syndrome.
RANDOM_SEED = 42            # Keeps the simulated inputs reproducible.
TIMING_REPEATS = 5          # Use the median of five timings for each input.

# This timing assumption only sets a reference line on the graphs.
# Following the approximate lattice-surgery time-step convention:
# one logical step = code distance * QEC round duration.
QEC_ROUND_MICROSECONDS = 1.0
OUTPUT_FOLDER = Path(__file__).resolve().parent / 'results' / 'simple'


def run_experiment():
    # 2. BUILD A NOISY SURFACE-CODE MEMORY CIRCUIT.
    # This stores a logical state and repeatedly checks for errors.
    circuit = stim.Circuit.generated(
        'surface_code:rotated_memory_z',
        distance=CODE_DISTANCE,
        rounds=MEASUREMENT_ROUNDS,
        after_clifford_depolarization=NOISE_PROBABILITY,
        before_round_data_depolarization=NOISE_PROBABILITY,
        before_measure_flip_probability=NOISE_PROBABILITY,
        after_reset_flip_probability=NOISE_PROBABILITY,
    )

    # 3. GIVE THE DECODER THE CIRCUIT'S ERROR MODEL.
    # The model tells it how errors can produce detection events.
    error_model = circuit.detector_error_model(decompose_errors=True)
    decoder = pymatching.Matching.from_detector_error_model(error_model)

    # 4. GENERATE THE INPUTS AND THE ANSWERS USED TO CHECK DECODING.
    # A syndrome contains detection-event bits: 1 means an unexpected parity.
    # The actual logical flips are held back from the decoder.
    sampler = circuit.compile_detector_sampler(seed=RANDOM_SEED)
    syndrome_samples, actual_logical_flips = sampler.sample(
        shots=NUMBER_OF_SAMPLES,
        separate_observables=True,
    )

    # Warm up the decoder before measuring it.
    for syndrome in syndrome_samples[:20]:
        decoder.decode(syndrome)

    # 5. DECODE EACH INPUT, TIME IT, AND CHECK THE ANSWER.
    results = []
    for sample_number, syndrome in enumerate(syndrome_samples):
        decode_times = []
        for repeat in range(TIMING_REPEATS):
            start_time = time.perf_counter_ns()
            predicted_logical_flips = decoder.decode(syndrome)
            elapsed_nanoseconds = time.perf_counter_ns() - start_time
            decode_times.append(elapsed_nanoseconds / 1000)

        decoding_succeeded = np.array_equal(
            predicted_logical_flips,
            actual_logical_flips[sample_number],
        )
        results.append({
            'sample_number': sample_number,
            'detection_event_count': int(syndrome.sum()),
            'decode_time_us': float(np.median(decode_times)),
            'logical_failure': not decoding_succeeded,
        })

    return results


def draw_graphs(results):
    # 6. SHOW TWO DIFFERENT QUESTIONS IN TWO GRAPHS.
    decode_times = [sample['decode_time_us'] for sample in results]
    event_counts = [sample['detection_event_count'] for sample in results]
    logical_step_us = CODE_DISTANCE * QEC_ROUND_MICROSECONDS
    two_step_budget_us = 2 * logical_step_us

    graphs = make_subplots(
        rows=2, cols=1,
        subplot_titles=[
            'How many syndrome samples take each amount of time?',
            'Do inputs with more detection events take longer?',
        ],
        vertical_spacing=0.18,
    )
    graphs.add_trace(
        go.Histogram(x=decode_times, nbinsx=25, name='Syndrome samples'),
        row=1, col=1,
    )
    graphs.add_trace(
        go.Scatter(
            x=event_counts, y=decode_times, mode='markers',
            marker=dict(size=6, opacity=0.5),
            customdata=[[r['sample_number'], r['logical_failure']] for r in results],
            hovertemplate='Sample %{customdata[0]}<br>Events: %{x}<br>'
                          'Decode: %{y:.2f} us<br>Logical failure: %{customdata[1]}<extra></extra>',
        ),
        row=2, col=1,
    )
    graphs.add_vline(
        x=two_step_budget_us, line_dash='dash', line_color='red',
        annotation_text=f'Assumed two-step budget: {two_step_budget_us:g} us',
        row=1, col=1,
    )
    graphs.update_xaxes(title_text='Decoding time (microseconds)', row=1, col=1)
    graphs.update_yaxes(title_text='Number of syndrome samples', row=1, col=1)
    graphs.update_xaxes(title_text='Active detection events in one input', row=2, col=1)
    graphs.update_yaxes(title_text='Decoding time (microseconds)', row=2, col=1)
    graphs.update_layout(
        title=f'Distance {CODE_DISTANCE}, {MEASUREMENT_ROUNDS} rounds, '
              f'{NUMBER_OF_SAMPLES} samples — local CPU decode-call timing',
        height=900, template='plotly_white', showlegend=False,
    )
    graphs.write_html(OUTPUT_FOLDER / 'simple_graphs.html', include_plotlyjs=True)


def main():
    results = run_experiment()

    # 7. SAVE THE RESULTS AND PRINT A SHORT SUMMARY.
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    with (OUTPUT_FOLDER / 'samples.csv').open('w', newline='') as output_file:
        table = csv.DictWriter(output_file, fieldnames=list(results[0]))
        table.writeheader()
        table.writerows(results)

    draw_graphs(results)
    failures = sum(sample['logical_failure'] for sample in results)
    times = [sample['decode_time_us'] for sample in results]
    print(f'Simulated {len(results)} syndrome samples.')
    print(f'Logical failures: {failures}')
    print(f'Median decoding time: {np.median(times):.2f} microseconds')
    print('Timing covers the decode call; hardware feedback and queues are excluded.')
    print(f'Open: {OUTPUT_FOLDER / "simple_graphs.html"}')


if __name__ == '__main__':
    main()
