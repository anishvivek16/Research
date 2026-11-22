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
