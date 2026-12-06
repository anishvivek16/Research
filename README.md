# Quantum decoder experiments

Compare MWPM, BP+OSD and union-find on identical Stim detection-event records. Run the commands from the repository root with Python 3.12 and the project environment active.

## Installation and verification

```powershell
python -m pip install -r requirements.txt
python verification/run_checks.py
```

## Distance-7 latency benchmark

```powershell
python qec_study/million_study.py --distance 7 --shots 1000000 --batch-size 1000 --seed 2026113700 --out results/d7_new
```

Use a new output directory for each run. For a quick check, set `--shots 20`. The script saves packed inputs, predictions, observed logical flips and individual call times, plus run settings and a summary CSV. Seeds control simulated inputs. Timings depend on the machine and workload.

## Circuit stall experiment

```powershell
python qec_study/latency_study.py --distances 15 --rounds 15 --noise 0.001 --shots 500 --seeds 42 43 --out results/stall_latency_d15
python qec_study/parse_benchmarks.py benchmarks/adder_n10_ft.qasm benchmarks/ising_n10_ft.qasm benchmarks/shor_n5_ft.qasm
python qec_study/stall_study.py --trials 200
```

The first command measures decoder calls and writes the JSON input used by the stall simulation. The parser builds gate-dependency DAGs from the supplied QASM circuits. The final command samples measured delays, converts them to logical cycles, and compares each delayed schedule with its zero-delay baseline. Generated files stay under `results/` and are ignored by Git.
