# Additional decoder comparison — October 26, 2026

All commands below assume the VS Code terminal is in **Research**, two folders above this file.

Run command:

```powershell
.\.venv\Scripts\python.exe .\qec_study\latency_study.py --decoders mwpm correlated-mwpm bp bp-osd union-find belief-find --shots 500 --seeds 42 43 --noise 0.001 0.003 --out results/decoder_comparison
```

Distances 3, 5, 7, extraction rounds equal to distance, two noise settings, two
seeds and 500 inputs per seed yield 6,000 unique trial IDs, each decoded by six
implementations: 36,000 timed calls. Binary patterns may repeat. Inputs are shared
across decoders. Each physical configuration has 1,000 trials per decoder.

## Example: distance 5, five rounds, noise parameter 0.003

| Decoder | Median (us) | p99 (us) | Combined failures / 1,000 | Unresolved syndromes |
|---|---:|---:|---:|---:|
| MWPM | 13.9 | 34.1 | 0 | 0 |
| Correlated MWPM | 15.2 | 38.7 | 2 | 0 |
| BP | 211.0 | 1268.5 | 373 | 373 |
| BP+OSD, order 0 | 209.0 | 1585.2 | 3 | 0 |
| Union-find, generalized inversion | 217.2 | 840.3 | 38 | 0 |
| Belief-find | 207.9 | 1526.7 | 1 | 0 |

Numbers are one local CPU session including the Python adapter and logical-output
projection. They do not characterize every implementation in these families.
Zero observed failures out of 1,000 is not zero failure probability: the approximate
95% Wilson upper bound is 0.38%. Small differences of 0, 1, 2 or 3 failures are not
evidence of a reliable accuracy ranking.

BP's 373 unresolved inputs are counted even when their logical prediction happens
to agree with truth. The separate logical-mismatch count is 80 for this example;
it overlaps the unresolved count. Hybrids use fallback to return syndrome-consistent
answers here, at additional processing cost. Their median need not be larger than
BP's in one noisy timing session; inspect distributions and repeat sessions.

These timings do not reproduce specialized FPGA union-find, streaming feedback
or published hardware latencies. Prior use differs by algorithm; the standalone
generalized union-find mode here is unweighted. The BP iteration cap is 30,
min-sum scaling is 0.625, and OSD is order zero. Other settings may change results.

Twelve automated tests passed, covering all supported codes at zero noise, shared
inputs, known corrections, DEM matrix conversion with correlated mechanisms and
logical distinctions, recording non-converged BP inputs, probability curves,
export, and earlier benchmark controls. Runtime checks compare matching batch
outputs or LDPC replay with the first predictions. Rendering/click interactions
remain manually unverified.

Open `results/decoder_comparison/latency_report.html`. Use the dropdown to compare
decoder curves at one fixed physical configuration. The CSV contains all groups.
