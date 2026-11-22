# Decoder latency probability study

All commands below assume the VS Code terminal is in **Research**, two folders above this file.

Start with `latency_study.py` for the updated target image: x = decoder latency,
y = probability of decoding a sampled syndrome **by** time t, P(T <= t).
This is an empirical cumulative distribution function (CDF), a rising step curve.
It is not the probability of one exact continuous latency, nor the fraction of
unique binary patterns. A count histogram and input-complexity scatter plot are
also included. Repeated sampled patterns are retained.

## Files to read in order

1. `latency_study.py`: settings, circuit generation, timing, correctness checks,
   summary statistics and saved evidence. Start at `main()`.
2. `decoder_adapters.py`: common interface for PyMatching and LDPC implementations.
3. `report_view.py`: independent responsive chart panels, external decoder legend,
   configuration controls, concise tables and selected-sample cards. This file does
   not run or time decoders. Each graph now has its own plotting canvas, avoiding
   shared subplot titles/legend spacing. Raw sample JSON is collapsed by default.
4. `refresh_report.py`: rebuild report presentation from existing results.

The report's sample counts include duplicates. Unique-pattern counting and
repeated timing distributions for each unique pattern remain future work.

## Run

```powershell
.\.venv\Scripts\python.exe .\qec_study\latency_study.py
```

The active study compares three decoders at distances 3, 5 and 7,
with rounds equal to distance, noise 0.001, and two seeds with 1,000 samples each.
Options are `mwpm`, `bp-osd`, and `union-find`. MWPM uses PyMatching;
BP+OSD and union-find use LDPC 2.4.1. Other options were removed on November 6.
Neural decoding is not implemented. A configuration dropdown keeps physical
distance/noise/rounds fixed while comparing the decoder curves.

BP uses parallel min-sum updates, scaling factor 0.625, one thread, and at most
30 iterations (change using `--bp-iterations`). BP+OSD uses order-zero OSD as its
fallback. Standalone union-find uses generalized cluster inversion:
it is not the specialized surface-code peeling implementation or an FPGA engine.

`decoder_adapters.py` converts the full Stim detector error model into sparse
check/logical matrices and prior probabilities for LDPC. Joint mechanisms stay
joint across decomposition separators, and differing logical effects remain
distinct. Standard matching applies its graph approximation to the
same model. Inputs and true logical flips are identical across all decoders.

Change the QEC code, noise, decoder modes, sample count, seeds or round count:

```powershell
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --code surface-x --distances 3 5 --noise 0.001 0.003 --shots 2000 --seeds 42 43 44 --out results/study_x
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --code repetition --decoders mwpm --distances 3 5 7 --out results/study_repetition
.\.venv\Scripts\python.exe -B .\verification\run_checks.py
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --shots 500 --noise 0.001 0.003 --out results/decoder_comparison
```

Supported codes are rotated surface-code X/Z memory and repetition-code memory.
These circuits protect/test their chosen observable; they do not constitute
universal logical-gate experiments or general decoder support for arbitrary codes.

## Read the outputs

Open `results/study/latency_report.html` in your browser. Choose one physical
configuration and compare all decoder CDFs above. Select one decoder for the lower
histogram and complexity plot. Legend controls isolate top curves. At x=10 us and
y=0.95, 95% of sampled inputs took at most 10 us (including unsuccessful answers).
The remaining 5% were slower. A left-shifted CDF indicates shorter measured
processing times, but accuracy must be considered alongside speed.

The latency axes default to log scale to separate microsecond and millisecond
results while retaining the full observed range. The scale selector switches to
linear. Histogram intervals are geometrically spaced, so counts are per unequal
microsecond-width interval, not probability densities. A point's position is not
artificially shifted to separate overlapping samples; real overlap is retained.
Red crosses in the complexity view identify combined decoder failures.

To update the layout using existing saved samples, without rerunning decoders:

```powershell
.\.venv\Scripts\python.exe .\qec_study\refresh_report.py results/decoder_comparison
```

This also writes `layout_comparison.png`, a static preview comparing the old
linear and new logarithmic view. The JavaScript configuration/decoder selection,
scale controls and bin coverage can be checked in a simulated DOM with:

```powershell
node verification/check_report_controls.cjs results/decoder_comparison/latency_report.html
```

The simulated-DOM checks do not replace a browser rendering test.

Click a curve point or scatter point to inspect a sample. Click a histogram bar
and choose among its samples. When a CDF step contains tied timings, clicking
selects one representative; the histogram can expose all samples in that bin.
The heatmap shows binary detector bits over check location and time. JSON details
include the selected correction edges, actual/predicted logical flips and outcome.
Node -1 is a boundary. Graph edges are not physical-qubit gate instructions.

- `summary.csv`: per-configuration sample counts, logical failures, approximate
  95% Wilson failure-rate intervals, mean, median, p95, p99, largest observed time,
  and fraction above the illustrative two-step budget.
- `samples.json`: all per-call observations and shared detector coordinates.
- `.npz`: saved syndrome matrices and sampled observable flips, shared by modes.
- `.stim`: exact generated circuits.
- `*_mechanisms.json`: maps LDPC correction IDs to the detector and logical effects
  of error-model mechanisms. These IDs are not physical-qubit indices.
- `metadata.json`: runtime versions, host information, parameters and timing method.

Do not pool failure rates across different distances/noise/code configurations.
Wilson intervals assume independent sampled trials; timing observations can be
correlated through host load. They are not confidence intervals for timing tails.

## Timing and correctness

Inputs are sampled before timing. Each mode is warmed up using a separate sample
set. Exactly one Python `decode` call is timed per input/mode. Decoder order rotates
across shots to reduce ordering bias. Timer overhead and the Python wrapper remain
included; the OS may interrupt a call. Edge inspection between calls can affect
caches, so comparative timings are exploratory and need independent sessions.
Sampling, model construction, edge extraction, verification and writing are untimed.

Matching corrections must explain their syndromes and have edge fault IDs agreeing
with the logical prediction; predictions are cross-checked against batch decoding.
LDPC candidate corrections are checked by multiplying the check matrix by the
candidate. Failure to explain a syndrome is recorded, not silently ignored or
treated as a benchmark bug. Deterministic replay checks individual LDPC predictions.
Logical outcomes are checked against sampled observable flips. The combined failure
count is unresolved syndrome OR wrong logical prediction. Component counts overlap.
Fallback flags and BP iteration counts help relate slow calls to algorithm behavior.

For LDPC, timed calls include copying its returned mechanism vector and projecting
it to logical flips; every adapter returns the same kind of logical output. Matrix
setup and correctness diagnostics are excluded. These are software-path costs,
not isolated C++ kernel measurements. Generalized union-find here does not consume
soft prior weights, while BP and matching use priors; this is an algorithm choice.

The budget assumes one QEC round takes 1 us and one logical time step approximately
d rounds. Change with `--qec-round-us`. Budget exceedance is computed afterward;
the decoder is not interrupted. This does not implement the paper's timeout
protocol, streaming windows, queueing, feedforward, or additional idle errors.
Finite memory blocks with matching boundaries are not a sliding-window decoder.

## Literature alignment and differences

[Delfosse et al., Section 3 / Figure 2](https://arxiv.org/html/2310.15313v1#S3)
studies PyMatching runtime distributions and percentiles, using Stim-generated
inputs and timing decoding separately from syndrome generation. Our rounds=d
default, probability curves and per-call timing follow that broad experimental
structure. We use smaller samples/distances, current software and different hardware.
The exact gate/idle noise schedule and timing implementation have not been matched,
so this is a literature-informed experiment, not a numerical reproduction.

[Maurya et al., Section 7.4 / Figure 17 in this PDF](https://pages.cs.wisc.edu/~amolavi/files/eurosys26.pdf)
connects measured latency tails with modeled scheduling and resource demand. Our
script measures service-time distributions only; it does not reproduce scheduling.

[Sparse Blossom](https://arxiv.org/abs/2303.15933) provides the algorithmic basis for
the standard matching mode. Amortized time per round, streaming response latency
and whole-block decode-call latency are different metrics.

## Remaining work

Repeat independent timing sessions, inspect equal-event-count inputs with different
geometry, and increase sampling before claiming rare-tail probabilities. Compare
additional implementations (including specialized peeling union-find and neural
decoders) on shared inputs, rather than assigning invented latency values. A separate scheduler would be needed for
magic-state availability, queues and feedback dependencies.

Browser rendering/click interactions still require manual verification in this
environment; automated checks cover calculations, exports and decoder consistency.

## New decoder references

- [LDPC BP documentation](https://software.roffe.eu/ldpc/ldpc/bp_decoder.html)
- [LDPC union-find documentation](https://software.roffe.eu/ldpc/ldpc/union_find_decoder.html)
- [LDPC belief-find documentation](https://software.roffe.eu/ldpc/ldpc/belief_find_decoder.html)
- [LDPC circuit-level integration example](https://software.roffe.eu/ldpc/stim_integration.html)

Some online documentation describes older LDPC signatures. Parameters above were
also checked against the installed 2.4.1 classes; the union-find method takes the
string `inversion` in this version.
