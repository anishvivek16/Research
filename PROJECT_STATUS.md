# Research status and handoff

Updated: **29 November 2026**.

## Million-shot decoder study

The distance-7 rotated surface-code memory run is complete. Stim generated
one million shots at noise 0.001 with seven syndrome-extraction rounds and
336 detector bits per shot. Each of the three decoders processed the same
inputs, for three million timed CPU calls.

| Decoder | Median (µs) | P95 (µs) | P99 (µs) | Failed decodes |
| --- | ---: | ---: | ---: | ---: |
| MWPM | 10.3 | 40.0 | 70.2 | 20 |
| BP+OSD | 495.6 | 4,119.3 | 6,659.6 | 45 |
| Union-find | 373.1 | 945.2 | 1,482.3 | 2,607 |

See the [summary](results/million_d7/summary.csv),
[CDF and histograms](results/million_d7/latencies.png), and
[run metadata](results/million_d7/metadata.json). The result folder contains
all 1,000 raw shards. The [study guide](qec_study/START_HERE.md#million-shot-cpu-latency-study)
describes the data format and the assumed 7 µs logical time step.

The separate distance-10 collection stopped after 37,000 shots when the
study switched to distance 7. Its metadata records the planned one million
shots. The completed shards document the actual count. The three pilot
runs are included for context. The earlier stall report uses the separate
distance-15 data described below.

## Purpose of the research

Study how the processing time of classical quantum error-correction decoders
varies across syndrome inputs, and how those delays could add waiting time to
a quantum computation. The project connects measured decoder latencies with
benchmark circuit dependencies and an explicitly defined cycle-accounting model.

Magic-state production, cultivation, injection branches and factory shortages
motivate the broader question. They are not simulated by the current experiment.

## Current presentation versus available measurements

**The simplified PDF, interactive comparison report and current Google Slides
still show distance 5**, five syndrome-extraction rounds, noise parameter 0.001,
and 1,000 inputs per selected decoder. Each timed input is a **120-bit
detection-event vector**, not a single detector bit or 120 physical qubits.

**Distance-15 measurements already exist separately**: 15 extraction rounds,
noise 0.001, 1,000 inputs per decoder, and **3,360 detector bits per input**.
These are the inputs used by the stall experiment. They must not be confused
with the distance-5 measurements displayed in the introductory presentation.

The user requested increasing the displayed study to distance 15, then said
**"not rn"** before any files or slides were changed for that request. The
distance-15 presentation update is therefore **deferred**, not completed, and
should not run until the user asks to resume it.

## What has been completed

### Decoder-latency experiment

- Stim generates noisy QEC memory circuits and sampled detection-event vectors.
- PyMatching supplies MWPM. LDPC supplies BP+OSD and generalized union-find.
- Active decoder options are only `mwpm`, `bp-osd`, and `union-find`.
- Each decoder sees identical sampled inputs within a physical configuration.
- After warmup, the script times one Python decode call per complete input.
- Known logical truth is withheld from the decoder and used afterward to score
  logical predictions. Available candidate corrections are also checked against
  detector parity and their logical projection.
- The timing includes adapter/projection work; acquisition, communication,
  queues and hardware controller feedforward are excluded.

The original comparison has 36,000 calls across six historical decoder variants,
distances 3/5/7, two noise settings and two seeds. Raw historical measurements
are preserved. Active reports filter to the requested three decoders.

### Graphs and reports

- The CDF plots `P(T <= t)`: the fraction of calls returned by time t.
- Histograms count sampled occurrences in latency intervals; repeated patterns
  are included. They do not enumerate distinct syndrome types.
- The interactive report now has just the CDF and selected-decoder histogram.
  Correctness statistics and clicked-sample records are collapsible.
- The simplified one-page PDF has a combined CDF and three separate histograms,
  with shared log-spaced bins and common axes.
- The extra subtitle and histogram footer were removed at the user's request.
- Curves retain measured outliers and include incorrect answers. Speed alone
  does not establish successful error correction.

Current distance-5 introductory results:

| Decoder | Inputs | Median (microseconds) | P95 (microseconds) | Failed answers |
| --- | ---: | ---: | ---: | ---: |
| MWPM | 1,000 | 10.7 | 15.9 | 0 |
| BP+OSD | 1,000 | 160.9 | 1,195.7 | 1 |
| Union-find | 1,000 | 123.8 | 258.5 | 2 |

These are measurements of these library implementations on this CPU, not a
universal ranking of decoder algorithms. Zero observed failures does not prove
zero failure probability.

### Benchmark DAGs

The supplied OpenQASM 2 circuits were parsed without optimization or synthesis.
Operation dependencies preserve order on shared quantum and classical wires.
The exports are cross-checked against Qiskit's native DAG and unit-cost depth.

| Circuit | Qubits | Operations | Dependency edges | Unit-operation depth |
| --- | ---: | ---: | ---: | ---: |
| Adder | 10 | 142 | 197 | 99 |
| Ising | 10 | 52,834 | 52,914 | 7,624 |
| Shor | 5 | 65 | 90 | 51 |

The files contain no measurements. The `_ft` filename is not proof of a physical
encoded fault-tolerant realization. DAG depth is not calibrated hardware time.
JSON, node/edge CSV, DOT and truncated PNG previews are saved; full exports
contain every operation. Input SHA-256 values are recorded.

### First stall model

`stall_study.py` samples the measured distance-15 latency pool for every gate,
converts microseconds to logical-cycle units and compares A (zero decoder delay)
with B (sampled decoder delay). It covers all three circuits and decoders, with
200 resampled trials for each pair in both DAG and serial execution: 3,600 runs.

The assumptions are explicit:

1. One modeled logical cycle is `d * SE_round_us`; the round duration is assumed
   to be 1 microsecond. At d=15, 30 microseconds equals two logical cycles.
2. Each non-barrier operation has ideal duration one cycle. Decoder time is
   added without overlap; each gate receives one complete-block decode job.
3. Fractional delays carry forward. Each full accumulated cycle adds a stall;
   equality counts. The final fraction is retained but not rounded up in B.
4. DAG dependencies preserve parallel work with unlimited decoder capacity.
   Serial execution follows source order. These are distinct schedules.
5. Failures do not cause retries or aborts. No extra syndrome workload during
   stalls or magic-state factory behavior is simulated.

The script saves continuous and ceiling counts as well as the floor convention.
Measured latency is real; circuit stall counts are simulated under these rules.
A four-page LaTeX/PDF report records settings, distributions and results.

## Google research material

- [Live Google research document](https://docs.google.com/document/d/1X6POwiXWJxF03_o5F9laCbe587IvnYSuhl_Er9LHsVs/edit)
- [Google Doc text snapshot](docs/GOOGLE_DOC_SNAPSHOT.md), captured on this handoff date.
  Embedded images and complex formatting remain in the live document. Historical
  sections may describe old decoder variants or earlier project stages.
- [Running Google Slides deck](https://docs.google.com/presentation/d/1_H6UMDfIu3THQRmS_RZL5ac5rUjebG6gikyMEJsIBR0/edit)

The running deck has five introductory slides based on the simplified PDF. It
uses the user's inserted **Geometric Overlays** template with **Times New Roman**.
It contains the cover, setup, CDF, three histograms and results summary. Native
text/tables are editable; plots are figures generated from the saved data.
Update this same native deck instead of re-importing the obsolete local draft.
Links do not change the Google files' sharing permissions.

## What needs to happen next

### Deferred user request: show distance 15

When the user resumes this request:

- Use the real data in `results/stall_latency_d15/`, not rescaled distance-5 times.
- Regenerate the simplified PDF/CDF/histograms and interactive display at d=15,
  rounds=15, noise=0.001; update the Slides setup and result statistics together.
- Update the stated input length from 120 to 3,360 bits for this configuration.
- Keep only the three agreed decoders, separate histograms, Times New Roman and
  the user's Google Slides template.
- Label the source dataset clearly. Preserve the older distance-5 evidence.
- Decide explicitly whether the reusable script/report defaults should change;
  they were not changed by the deferred request.

### Scientific follow-up

- The latest Google Doc notes also mention scaling datasets toward one million
  samples. Treat this as a proposed study size, not an experiment already run or
  authorization to start it now. Plan runtime and storage before collecting it.
- The notes mention `d^3` as an input-size estimate. For this actual d=15,
  15-round Stim circuit the measured vector length is **3,360**, not 3,375.
  Read `circuit.num_detectors` or the saved input shape instead of guessing.

- Discuss the no-overlap model, one-cycle gate costs, every-gate decode workload,
  fractional accumulation and decoder-resource assumptions with the PI.
- Diagnose extreme CPU timing observations before interpreting them as intrinsic
  algorithmic cost. The d=15 MWPM pool includes a 61,041.6-microsecond observation;
  resampling it can materially affect long circuits.
- Add configurations or repeated timing sessions when needed to test robustness.
  More resampled schedules do not create new physical latency measurements.
- Separate service latency, throughput, queueing and feedback deadlines when
  comparing with literature or specialized hardware implementations.
- Maintain the running Slides deck as new questions, measurements and results
  arrive. Do not present magic-state or hardware timing models as completed work.

## Files and reproduction

| Path | Purpose |
| --- | --- |
| `qec_study/latency_study.py` | Sample inputs, time calls and score answers |
| `qec_study/decoder_adapters.py` | Three decoder configurations and diagnostics |
| `qec_study/report_view.py` | Two-graph interactive report |
| `qec_study/refresh_report.py` | Regenerate a display from saved measurements |
| `qec_study/export_graphs_pdf.py` | Generate the simplified PDF's figures/LaTeX |
| `qec_study/parse_benchmarks.py` | QASM-to-DAG export and cross-checks |
| `qec_study/stall_study.py` | Latency sampling, cycle accounting and LaTeX report |
| `verification/` | Automated correctness and report-control checks |
| `results/decoder_comparison/` | Historical raw timings and current d=5 presentation |
| `results/stall_latency_d15/` | Separate measured d=15 dataset |
| `results/stall_study/` | Modeled schedules, summary CSVs and report |
| `results/benchmark_dags/` | Full DAG exports and previews |

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B verification/run_checks.py
.\.venv\Scripts\python.exe -B qec_study/refresh_report.py
.\.venv\Scripts\python.exe -B qec_study/export_graphs_pdf.py
.\.venv\Scripts\python.exe -B qec_study/stall_study.py
```

The two PDF exporters create LaTeX source; compile it with a local LaTeX engine,
for example `tectonic results/decoder_comparison/graphs_only.tex`. Generated PDFs
are committed for convenient viewing. Tectonic and the virtual environment are
not vendored into this repository. Recollecting latency data will produce new
CPU timings even when syndrome-generation seeds are unchanged.

The last completed suite contains **29 passing tests**. Report-control checks
also passed using Node and a simulated DOM; those checks do not constitute a
real-browser rendering test. PDFs and the Google Slides deck were visually
reviewed. Tests support checked behavior, not correctness for all possible inputs.

## Repository scope

Relevant code, original benchmark inputs, principal measurements, DAG exports,
reports and supporting notes are included. Exploratory/smoke result folders,
local environments, downloaded tools and slide-build caches remain local.
The large first-trial `gate_trace.csv` can be regenerated with `stall_study.py`;
summary statistics and all individual schedule runs are included in Git.
