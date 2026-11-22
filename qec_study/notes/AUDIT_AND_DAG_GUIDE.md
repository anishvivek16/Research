# Decoder study audit and benchmark DAGs

Project update - 6 November 2026

## 1. What is being built, and what is complete now

The larger research goal is to understand how classical decoding time can slow
an error-corrected quantum computation. There are two different inputs to that
question: a distribution of decoder processing times, and a quantum benchmark
describing which gates depend on which earlier gates.

The latency study supplies the first input. The newly added QASM-to-DAG parser
supplies the second. A scheduler that combines them and inserts stalls is a later
stage. No decoder-delay schedule or A-versus-B runtime claim has been produced
in this update.

## 2. QEC, syndrome extraction, and decoder answers

Quantum error correction (QEC) encodes protected logical information across
physical qubits. Repeated check measurements provide information about errors
without simply reading out the stored logical state. SE in the meeting notes
means syndrome extraction: the operations and measurements used to obtain these
checks. A syndrome-extraction round is not itself a logical gate.

The current simulator forms detection-event bits from the check measurements.
These bits describe unexpected parities or changes relative to the circuit's
expectations. One timed input is a vector covering a complete finite block of
measurement rounds. It is not one detector bit or a single physical error.

The decoder estimates a correction or its logical effect. Different physical
errors can have the same detector pattern, so a correction can explain the
syndrome while still having the wrong logical effect. Both properties are checked.

## 3. The active decoder choices

The active code now accepts only mwpm, bp-osd, and union-find. MWPM uses the
PyMatching minimum-weight matching implementation. BP+OSD uses LDPC's min-sum
belief propagation with an order-zero ordered-statistics fallback. Its BP stage
has a configurable iteration limit, currently 30. Union-find uses LDPC's
generalized cluster-inversion implementation and is unweighted in this setup.
It is not a specialized FPGA peeling engine.

The experiment invokes existing library algorithms; it does not claim to have
implemented blossom or belief propagation from scratch. The adapter code handles
model translation, a common logical-output interface, and correctness diagnostics.
Historical six-decoder files remain historical evidence. New runs contain only
the three selected decoders, and refreshed reports show only those three.

## 4. What is actually timed

Stim generates the sampled syndrome inputs and true logical flips before timing.
Every selected decoder receives identical samples. The true logical flips are
reserved for scoring and are never supplied to the decoder as an input.

After warmup, each sample is processed with one timed Python decode call. Decoder
order rotates across samples. The measurement includes the adapter and any work
needed to convert a candidate error vector into logical flips. Generating inputs,
constructing models, inspecting corrections, replay checks and writing output
files are outside the timed region. New metadata also records the timer resolution.

This is local CPU service time. It excludes acquisition, communication, queues
and controller feedforward. OS interruptions, cache effects and wrapper overhead
can affect the observed distribution. These results cannot be presented as pure
C++ kernel latency or a hardware measurement-to-action latency.

## 5. How to read the probability graph

At latency t, the CDF height is F(t) = P(T <= t): the fraction of sampled calls
that have returned by t. A height of 90% is a probability of 0.90, not 90. At
20 microseconds and 0.90, 90% of calls returned within 20 microseconds.

The CDF includes failed answers, so the failure table must accompany the speed
comparison. The histogram counts sampled occurrences within intervals, including
repeated binary patterns. It does not count distinct syndrome types. Logarithmic
axes change visual spacing only; no outliers are removed. The slowest of a finite
sample is not a proven worst-case bound. A completion setting of 100% would refer
only to the largest observed sample unless a separate bound were established.

## 6. What was checked in the audit

The code's failure logic counts an unresolved syndrome OR an incorrect logical
prediction. Those component counts can overlap. Matching edges are checked against
both detector parity and the returned logical prediction. LDPC candidates are
checked through the detector matrix; an additional check now verifies that their
logical projection agrees with the returned prediction too.

The DEM-to-matrix conversion keeps joint error effects together across Stim's
decomposition separators. Effects with identical detector bits but different
logical flips remain distinct. Duplicate full effects combine by XOR probability.
Tests exercise these distinctions rather than assuming conversion correctness.

Twenty-one automated tests passed after the update. They cover known corrections,
zero-noise controls, shared samples, matching batch checks or LDPC deterministic
replay, BP+OSD fallback, CDF and histogram arithmetic, preservation of outliers,
and the new DAG construction. A fresh 50-input smoke run completed all three
decoders. Report controls also passed simulated-DOM checks. Actual browser rendering
is a separate manual check. Passing tests is evidence for the checked behavior,
not proof that every decoder implementation or performance claim is universally
correct. No fabricated or analytically assigned runtime curves were introduced.

## 7. What a benchmark DAG represents

OpenQASM is a text representation of a quantum circuit. A statement such as
cx q[0],q[1] applies a controlled-X gate to two qubits. In a directed acyclic graph
(DAG), each operation becomes a node. An arrow A -> B means B must follow A.
Following arrows cannot bring us back to an earlier node.

The parser tracks the last operation on every quantum and classical wire. When a
new gate touches a wire, it receives an edge from that wire's previous operation.
A two-qubit operation waits for the preceding work on both operands. Independent
operations on disjoint wires can remain parallel. Shared-wire order is preserved
even when a more sophisticated optimizer might commute gates.

For example, H on q[0] and X on q[1] can occupy the same unit layer. A following
CX on q[0],q[1] depends on both. T on q[0] afterward depends on that CX. The
dependency depth is three unit layers, although the source lists four gates.

Qiskit reads OpenQASM 2 in strict mode. Our explicit wire-tracking DAG is compared
with Qiskit's native operation dependencies. Operation counts, operand ordering,
acyclicity and unit-cost depth are checked. Unsupported operations fail explicitly;
they are not silently omitted. Barriers are zero-cost ordering fences. General
dynamic control flow and unsupported rotations are not accepted by this exporter.

## 8. Results for the supplied benchmarks

Adder: 10 qubits, 142 gate nodes, 197 distinct dependency edges, and unit-operation
depth 99. It contains 32 T gates and 24 T-dagger gates, 56 combined.

Ising: 10 qubits, 52,834 gate nodes, 52,914 dependency edges, and unit-operation
depth 7,624. It contains 20,728 T gates and no T-dagger gates.

Shor: 5 qubits and a declared 5-bit classical register, 65 gate nodes, 90 dependency
edges, and unit-operation depth 51. It contains 14 T gates and 9 T-dagger gates,
23 combined. The classical register is unused in the supplied circuit.

None of the three supplied files contains measurement operations. All contain
only X, H, S, CX, T or T-dagger as applicable. There are no CCZ gates to convert.
The parser adds no measurements or gates. It does not prove that these circuits
implement the intended algorithm or provide an encoded fault-tolerant realization;
it checks faithful parsing and dependency representation of the supplied files.

The input files are unchanged copies in benchmarks/. Full JSON, node/edge CSV and
Graphviz DOT outputs are in results/benchmark_dags/<benchmark>/. Each JSON stores
the source SHA-256. PNG previews show only the first 45 operations for readability;
the full exported DAG is not truncated. Orange preview nodes are T or T-dagger.

## 9. Convert latency into logical time carefully

The photo specifies the modeling convention that one logical cycle spans d rounds
of syndrome extraction. If one SE round is assumed to take tau_SE = 1 microsecond,
then tau_logical = d * tau_SE. A measured latency x microseconds corresponds to
y = x / (d * tau_SE) logical cycles. At d=15 and tau_SE=1 microsecond, 30 microseconds
is two logical cycles. If x is already expressed as a number of SE rounds, divide
that count by d; do not divide by d twice.

This approximate d-round convention is used in lattice-surgery resource models,
including Litinski's A Game of Surface Codes. It is not a universal duration for
every logical gate. A DAG layer has not yet been assigned such a hardware duration.
Distance also changes decoder workload. Dividing a distance-5 latency by 15 does
not turn it into a measured distance-15 latency; the distribution must match the
chosen code distance and round count before making that comparison.

## 10. What is reserved for the next stage

The proposed next model would attach a chosen decoder and distance to gates,
sample compatible measured latencies, convert them into logical-time units, and
compare an ideal schedule with a decoder-delayed schedule. Treating a decode as
required at every gate is a proposed workload assumption, not a statement that
all Clifford gates universally require immediate decoder feedback.

Before implementing stalls, specify whether decoding overlaps a gate's existing
time budget, where fractional delays accumulate, whether independent DAG branches
use separate resources, and whether a boundary is y>1 or y>=1. Exactly filling one
available cycle does not automatically imply an additional cycle is necessary.
Summing delays globally would serialize independent branches; rounding after each
gate may overcount compared with retaining a fractional remainder. The figure and
typed notes differ at the equality boundary, so this must be resolved explicitly.

A dummy/stall cycle means waiting while preserving the computation, potentially
continuing QEC. It should not be represented by inserting a functional gate such
as H or S. Completion-probability knobs also need a definition: sampling a full
distribution, choosing a percentile, and enforcing a timeout are different models.
The handwritten PnP abbreviation remains unresolved and has not been assigned an
invented technical expansion.

## 11. Files to read and commands

Read latency_study.py for input generation, timing and statistics;
decoder_adapters.py for decoder configuration and output checks;
report_view.py for graphs; refresh_report.py for display-only regeneration; and
parse_benchmarks.py for the new QASM dependency parser. Tests are in verification/.

From the Research folder, parse the supplied circuits with:
.\.venv\Scripts\python.exe -B qec_study/parse_benchmarks.py benchmarks/adder_n10_ft.qasm benchmarks/ising_n10_ft.qasm benchmarks/shor_n5_ft.qasm

Run checks with:
.\.venv\Scripts\python.exe -B verification/run_checks.py

The historical timing data is retained rather than relabeled as a fresh run. The
current graphs expose only the three requested decoders. Default distance settings
remain small exploratory values; d=15 or d=25 must be deliberately benchmarked
before their latency distributions can be used in a calibrated stall experiment.

## 12. References

Qiskit OpenQASM 2 parser: https://quantum.cloud.ibm.com/docs/en/api/qiskit/qasm2
Qiskit circuit-to-DAG conversion: https://quantum.cloud.ibm.com/docs/en/api/qiskit/converters
Qiskit DAGCircuit representation: https://quantum.cloud.ibm.com/docs/en/api/qiskit/qiskit.dagcircuit.DAGCircuit
Litinski, A Game of Surface Codes: https://quantum-journal.org/papers/q-2019-03-05-128/
Delfosse et al., decoder speed/accuracy trade-off: https://arxiv.org/abs/2310.15313
Sparse Blossom: https://arxiv.org/abs/2303.15933

These references motivate the methodology. The local timing results are not an
exact numerical reproduction of those publications or a hardware latency guarantee.
