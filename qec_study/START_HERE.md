# Read these files first

This folder contains the current decoder-latency study and benchmark DAG parser.
Background material is in `notes/`. Older scripts are in `Research/archive/`,
and optional tests are in `Research/verification/`.

## Suggested reading order

1. **[notes/CODE_WALKTHROUGH.md](notes/CODE_WALKTHROUGH.md)** — what a QEC configuration means and how the study works.
2. **latency_study.py** — the main experiment. Begin at `main()`, then follow
   `make_circuit()`, `measure_inputs()`, `summarize()` and `write_report()`.
3. **decoder_adapters.py** — how each decoder is configured and checked.
4. **report_view.py** — how the saved data becomes the probability curves and
   interactive report. This does not run the decoders.
5. **refresh_report.py** — rebuild the report from existing measurements.
6. **parse_benchmarks.py** — read the supplied QASM circuits and export dependency
   DAGs without changing gates or inserting stalls.

Active decoder choices are **MWPM, BP+OSD and union-find**. Historical notes may
describe the earlier six-decoder comparison; those measurements remain archival.

Read `notes/STUDY_GUIDE.md` for settings and limitations,
`notes/DECODER_COMPARISON.md` for the initial comparison, and
`notes/LATENCY_NOTES.md` for background timing definitions.

## Run from the Research folder in the VS Code terminal

```powershell
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --shots 500 --seeds 42 43 --noise 0.001 0.003 --out results/decoder_comparison
```

Only redraw the saved graphs:

```powershell
.\.venv\Scripts\python.exe .\qec_study\refresh_report.py
Start-Process .\results\decoder_comparison\latency_report.html
```

Run current study tests:

```powershell
.\.venv\Scripts\python.exe -B .\verification\run_checks.py
```

Results remain in **Research/results/** and the Python environment remains in
**Research/.venv/**. You do not need to move either into this folder.

Parse the three supplied benchmarks:

```powershell
.\.venv\Scripts\python.exe -B .\qec_study\parse_benchmarks.py .\benchmarks\adder_n10_ft.qasm .\benchmarks\ising_n10_ft.qasm .\benchmarks\shor_n5_ft.qasm
```

The output is in `results/benchmark_dags/`. Start with its `summary.csv`, then
look at a benchmark's `dag_preview.png` and `dag.json`. Full graphs are exported;
the previews deliberately show only the first 45 operations.

## Million-shot CPU latency study

`million_study.py` generates one million independent simulated shots by default.
Every decoder gets the same shots, for three million timed calls overall.
The circuit uses rotated surface-code Z memory with rounds equal to distance
and noise 0.001. The default is distance 7, the smaller option on the
whiteboard. Distance 9 is also available for a follow-up.

| Distance | Data qubits | Detector bits per shot |
| ---: | ---: | ---: |
| 5 (original comparison) | 25 | 120 |
| 7 | 49 | 336 |
| 9 | 81 | 720 |
| 10 | 100 | 989 |
| 15 | 225 | 3,360 |

The data-qubit count is \(d^2\). The script gets the exact syndrome length from
Stim's circuit. \(d^3\) is a scaling estimate for a block with \(d\) rounds.

```powershell
.\.venv\Scripts\python.exe -B qec_study/million_study.py --distance 7 --out results/million_d7
```

Use a fresh output directory. Each completed NPZ shard contains packed syndrome
bits (little-endian within each byte), separate logical truth, per-decoder
predictions, elapsed nanoseconds, syndrome checks, and BP fallback flags.
`metadata.json` records decoder column order, package and circuit provenance,
and the parameters needed to regenerate inputs. The seed for each shard and
its starting shot index are stored in that shard. Summary percentiles and the
CDF use all recorded calls, including outliers and failed answers. Each
histogram counts sampled inputs, including repeated syndrome patterns.
`COMPLETE` appears after the final summary and plots have been written.

The timing model assumes one logical cycle consists of `d` syndrome-extraction
(SE) rounds. With `--round-us 1.0`, a logical cycle at distance 7 takes 7 µs,
so 21 µs of decoding is three modeled cycles. In general, divide the measured
decode time by `d * round_us`. The summary reports percentiles in both units.
The round duration is a model input and does not change the recorded CPU times.

The timer measures one warmed-up CPU decode call including its Python adapter.
Decoder construction, Stim sampling, scoring, and disk writes are outside that
timer. The compact study checks correction parity and logical outputs on every
shot. The verification suite separately checks replay on a small set.
These measurements characterize these library configurations on this computer.
They do not include streaming, queueing, or hardware feedback.

## Gate stalls and the LaTeX report

`stall_study.py` samples one measured complete-syndrome latency for each gate,
converts microseconds to logical cycles, and carries fractional delays forward.
It compares zero-delay and delayed runs, both along the DAG and in source-order
serial execution. The explicit first model adds decoder time without overlap;
each ideal non-barrier operation costs one cycle. These are assumptions, not
calibrated gate durations or a hardware feedback simulation.

The saved distance-15 dataset has 1,000 measured inputs per decoder. Reproduce
the resampling and report source with:

```powershell
.\.venv\Scripts\python.exe -B .\qec_study\stall_study.py
```

Read `results/stall_study/report.pdf` or edit its `report.tex`. Inspect
`summary.csv` for the comparison, `runs.csv` for all resampled trials, and
`gate_trace.csv` for every gate in the first trial with its sampled latency
and serial fractional accumulator. `manifest.json` records settings and hashes.

To collect fresh compatible CPU measurements first (timings change by session):

```powershell
.\.venv\Scripts\python.exe -B .\qec_study\latency_study.py --distances 15 --shots 500 --seeds 42 43 --out results/stall_latency_d15
```

Compile the report with a LaTeX installation, or the local Tectonic executable:

```powershell
.\.tools\tectonic\tectonic.exe --outdir results/stall_study results/stall_study/report.tex
```
