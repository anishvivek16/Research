# Supplied benchmark inputs

These are unchanged copies of the three QASM files supplied from Downloads.
Originals are preserved. SHA-256 hashes in the generated DAG JSON identify the
exact source bytes. They contain logical gate descriptions, not a calibrated
surface-code implementation. The `_ft` filename alone is not proof of an encoded
fault-tolerant implementation.

Run from Research:

```powershell
.\.venv\Scripts\python.exe -B qec_study/parse_benchmarks.py benchmarks/adder_n10_ft.qasm benchmarks/ising_n10_ft.qasm benchmarks/shor_n5_ft.qasm
```

No optimization, synthesis, measurement insertion or decoder-stall insertion is
performed. The original gates, including T-dagger, remain separate nodes.
