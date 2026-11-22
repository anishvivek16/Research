# What the experiment does

All commands below assume the VS Code terminal is in **Research**, two folders above this file.

Research question: given a QEC code, noise model and decoder, what fraction of
sampled syndrome inputs returns an answer by each time t, and how often are those
answers correct?

## What a QEC configuration means

`surface-z_d5_r5_p0.001` fixes the physical experiment:

- `surface-z`: rotated surface-code memory, testing its logical Z observable.
- `d5`: code distance 5.
- `r5`: five syndrome-extraction rounds, not five logical gates.
- `p0.001`: noise parameter 0.001 = 0.1% for the configured noise channels.

The saved decoder comparison has six physical configurations: distances 3, 5, 7
(each with rounds equal to distance), crossed with noise 0.001 and 0.003. They all
use surface-z. The script also supports surface-x and repetition circuits; these
choices are not additional configurations already present in that saved run.
Decoder choice is separate: all six decoder options see the same trials within
each configuration. Seeds and shot counts control sampling, not code structure.
`--shots 500 --seeds 42 43` gives 1,000 trials per physical configuration per decoder.

## Which files matter now

| File | Role |
|---|---|
| `latency_study.py` | Run this to generate inputs, time decoders, check answers, save results |
| `decoder_adapters.py` | Connect PyMatching/LDPC implementations to the common experiment interface |
| `report_view.py` | Calculate display series and build the report's independent chart panels |
| `refresh_report.py` | Redraw saved results and static preview without rerunning decoding |
| `test_latency_study.py` | Check probability calculations, shared inputs, statistics and exports |
| `test_decoder_adapters.py` | Check error-model translation, known corrections and unresolved BP inputs |
| `test_benchmark.py` | Earlier correctness controls that remain useful |
| `check_report_controls.cjs` | JavaScript controls test in a simulated DOM, not a rendering test |

`benchmark.py` and `simple_benchmark.py` are earlier experiments. Neither is needed
to run the current six-decoder study. Read `simple_benchmark.py` only if a smaller
single-configuration example is easier to learn from first.

## Follow the execution

1. `latency_study.main()` reads code, distance, noise, shots, seeds and decoder
   choices from the command line. A configuration fixes the physical circuit;
   seeds supply multiple sample sets for that configuration.
2. `make_circuit()` builds a noisy memory circuit in Stim. Distance controls code
   size/protection; rounds controls repeated check extraction. Noise configures
   specified channels, not the overall logical failure probability.
3. `measure_inputs()` asks Stim for detection-event vectors and true logical flips.
   Each row is a complete finite-block input. The truth is used for scoring only.
   Every selected decoder receives the same input rows.
4. `make_decoder()` in `decoder_adapters.py` configures the existing PyMatching or
   LDPC library implementation. Adapters make all outputs mean logical-flip
   predictions, despite different internal correction representations.
5. Separate warmup inputs prepare each implementation. For each measured input,
   one call is timed with `perf_counter_ns`; nanoseconds are converted to us.
   Decoder ordering rotates across shots. The timer includes the adapter's work.
6. After timing, the correction is checked against the syndrome and the predicted
   logical flip is checked against truth. Either inconsistency counts as a failed
   answer. Syndrome consistency alone does not guarantee logical success.
7. `summarize()` computes per-configuration/per-decoder failures, uncertainty
   intervals, timing percentiles and the illustrative logical-step budget fraction.
   It does not pool different physical tasks into one accuracy number.
8. `write_report()` delegates display to `report_view.py`. This stage reads the
   observations; it does not retime or resample the experiment.

## Read the report

The top curve is an empirical CDF, P(T <= t). Times [2,2,5,8] us yield fractions
0.5 at 2 us, 0.75 at 5 us and 1 at 8 us. It measures returned answers including
failed answers, so compare it with the correctness table. A flat region means few
observed completion times there; it is not a failure probability.

The histogram counts sampled occurrences in each time interval for one decoder.
The intervals are geometrically spaced, so it is a count plot, not a probability
density per microsecond. The scatter plot relates active detection-event count
to latency. Same count does not mean same pattern; geometry also matters.

Latency defaults to log scale to separate microsecond and millisecond behavior.
This changes spacing only. No sample or outlier is removed. Real overlap remains.
Select one physical configuration, compare CDFs, then choose a decoder for the
lower plots. Clicking selects saved inputs; it does not rerun them in the browser.

## Interpret with care

This is offline CPU service time, not acquisition, queue, transport or feedback
latency. The largest sample is not a proven worst case. A 1,000-shot sample gives
limited rare-event evidence; zero failures is not proof of zero failure rate.
The logical-step conversion assumes step duration = distance * QEC round duration.
It is a reference budget, not an observed gate duration or enforced timeout.

The saved six-decoder comparison has 6,000 trial IDs, each used by six decoders,
for 36,000 timed answers. Trials may share identical binary patterns. The script
does not yet count distinct pattern types per bin or characterize each pattern's
timing distribution across repeated measurements. It also does not model factories,
state buffers, streaming windows or gate scheduling.

## Commands

Run the measured comparison:

```powershell
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --shots 500 --seeds 42 43 --noise 0.001 0.003 --out results/decoder_comparison
```

Only refresh layout using existing measurements:

```powershell
.\.venv\Scripts\python.exe .\qec_study\refresh_report.py
Start-Process .\results\decoder_comparison\latency_report.html
```
