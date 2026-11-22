# QEC decoder latency research

Start with **[PROJECT_STATUS.md](PROJECT_STATUS.md)** for the completed work,
current results, Google research links, and deferred distance-15 update.

The simplified PDF and introductory slides currently use **d=5**. Separate
**d=15** measurements and a stall-model report already exist; the user deferred
switching the presentation to d=15. See the status sheet before changing datasets.

The current study is organized in **qec_study/**.

Start with [qec_study/START_HERE.md](qec_study/START_HERE.md) for the reading order
and updated run commands, then [the walkthrough](qec_study/notes/CODE_WALKTHROUGH.md).

The main script is [latency_study.py](qec_study/latency_study.py). Decoder
implementations are connected through [decoder_adapters.py](qec_study/decoder_adapters.py),
and [report_view.py](qec_study/report_view.py) builds the interactive graphs.

Existing measurements and reports remain in `results/`. The installed Python
virtual environment remains in `.venv/`; dependency versions are in `requirements.txt`.

Older experiments are in `archive/`. Optional correctness checks are in
`verification/`. The main study folder contains the study scripts and DAG parser,
the starting guide, and a `notes/` folder.

The active decoders are **MWPM, BP+OSD and union-find**. Supplied QASM inputs are
in `benchmarks/`; full parsed dependency DAGs are in `results/benchmark_dags/`.
See [the November 6 audit and teaching notes](qec_study/notes/AUDIT_AND_DAG_GUIDE.md).
