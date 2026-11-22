# Research Notes — Google Doc snapshot

Snapshot date: 21 November 2026.

Live document: https://docs.google.com/document/d/1X6POwiXWJxF03_o5F9laCbe587IvnYSuhl_Er9LHsVs/edit

This is a text snapshot, including historical notes. Embedded images and complex formatting remain in the live document. Consult [PROJECT_STATUS.md](../PROJECT_STATUS.md) for current status; older sections may describe superseded decoder choices or work that was completed later.


## Tab 1

# Research walkthrough: what I am studying and what I have built
## Purpose of these notes
This is my guide to understanding the project from the beginning, explaining what the code does, and describing the work to my PI. The central question is: how does the time needed to decode quantum error-correction information affect the progress of a quantum computation? The project currently has two working pieces: a decoder-latency experiment and a parser that turns benchmark circuits into dependency graphs. Connecting those pieces through a stall model is the next stage.
## 1. Start with the research question
A quantum computer repeatedly gathers information about errors. A classical decoder processes that information and estimates a correction or its logical effect. If an operation needs that answer before it can continue, a late answer may create a wait. I want to understand the distribution of those processing times, which decoder characteristics affect it, and how those times could translate into extra runtime for a benchmark circuit.
The motivation also includes magic-state production and consumption for non-Clifford operations such as T gates. These processes can introduce probabilistic outcomes and resource waits. The work completed so far measures decoder processing time; it does not yet simulate a magic-state factory, cultivation, injection corrections, or factory shortages. These are related sources of delay that must be modeled separately before combining them.
A useful correction to the original discussion: a random measurement outcome during T-state injection is not automatically a failed gate. Different outcomes can require different known corrections. A claimed 50% failure probability therefore needs a specific protocol and definition of failure. It is not a blanket failure rate used in our present experiment.
## 2. The background I need to explain the project
QEC means quantum error correction. It protects logical information by distributing it across physical qubits. A physical qubit is a hardware element; a logical qubit is the protected information represented by an encoded collection of physical qubits. Code distance d is a measure of the code's protection: larger distance generally requires more physical resources and changes the decoding workload.
SE means syndrome extraction. A round consists of the checks used to collect error information. The checks do not simply measure and reveal the stored logical state. In our Stim circuits, detector bits indicate unexpected measurement parities relative to the circuit's expectations. I often call the resulting binary vector a syndrome input, but more precisely the timed input is a detection-event vector spanning an entire finite block of rounds.
The decoder receives that vector and a model of possible errors. It returns an estimated logical flip or a correction from which that logical flip is calculated. The simulator also knows the actual logical flip for each sampled trial. That truth is used afterward to score the answer; it is not given to the decoder.
Two checks matter. First, does the candidate correction explain the observed detection events? Second, does it have the correct logical effect? A candidate can pass the first check and fail the second because different physical error patterns can produce the same detection events.
## 3. How the experiment grew out of the whiteboard graph
The original discussion connected syndrome count, decoding time and logical cycles. The later photograph clarified the plot I should generate: decoder latency on the horizontal axis and cumulative completion probability on the vertical axis. The working graph is an empirical cumulative distribution function, or CDF. It shows the fraction of sampled decoder calls that have finished by each time.
For example, if the curve reaches 0.90 at 20 microseconds, 90% of the sampled calls finished within 20 microseconds. Equivalently, the completion percentage is 90%. This is not the probability of taking exactly 20 microseconds. A steep increase means many observations have similar runtimes; a gradual increase or long right tail means runtimes are more spread out.
The graph is built from measured timings. It is not fitted to resemble the whiteboard sketch. Different shapes can arise from the algorithm, input difficulty, fixed overhead, iteration limits and operating-system noise. The curve alone does not identify which cause dominates. The slowest observation is the maximum of this sample, not a proven worst-case latency.
A related histogram counts sampled calls in latency intervals. Repeated detection-event patterns are counted again when sampled again. We have not enumerated every distinct syndrome pattern or counted how many unique patterns belong to each latency class. That is a separate experiment if the PI's phrase 'types of syndrome' means distinct binary patterns.
## 4. Follow one trial through the code
First, latency_study.py creates a noisy memory experiment with Stim. The configurable QEC families include rotated surface-code Z and X memory and repetition-code memory. A configuration includes the circuit family, code distance, number of syndrome-extraction rounds and physical noise setting. The shot count controls how many inputs are sampled; the seed controls reproducibility.
Second, Stim samples detection-event vectors and the associated actual logical flips. Each selected decoder gets the same sampled inputs within a configuration. This makes the comparison more meaningful than sampling a different set of errors independently for each decoder.
Third, decoder_adapters.py constructs each library decoder and translates its output into a common logical-prediction format. Decoder construction and input generation happen before the measured calls. Warmup runs reduce the influence of first-use behavior.
Fourth, a high-resolution timer surrounds one Python decode call for one complete sampled input. Decoder order rotates across inputs. The recorded time includes adapter work and any logical projection performed inside that call. Correction inspection and scoring happen outside the timed region.
Fifth, the code compares the answer with the sampled logical truth and checks the available correction diagnostics. It records timings, failures and supporting information. The report then summarizes the observations and draws the CDFs and histograms.
This measures local CPU service time for a finite input block. It excludes physical syndrome acquisition, transfer to a decoder, queueing and controller feedforward. It is not a measurement of an FPGA or a pure underlying C++ kernel. A block containing d rounds is also not a measurement of processing just one detector bit.
## 5. Why compare these three decoders?
MWPM: minimum-weight perfect matching, implemented through PyMatching. It uses a graph-like error model to find a likely explanation for detection events. Its runtime depends on the implementation and the matching problem created by the input. The measurements here concern PyMatching on this CPU, not every matching decoder or hardware implementation.
BP+OSD: belief propagation followed, when necessary, by ordered-statistics decoding, implemented through the LDPC library. BP iteratively updates beliefs about errors. Its convergence behavior can affect latency. The current setup uses min-sum BP with a 30-iteration limit and order-zero OSD. These settings matter: this is not a general benchmark of every possible BP or OSD configuration.
Union-find: the active LDPC implementation groups and resolves error-related clusters through generalized cluster inversion. Our setup is unweighted. Cluster structure and the work of resolving clusters can affect runtime. This implementation should not be equated with a specialized surface-code peeling circuit or hardware union-find engine.
The active choices are now only mwpm, bp-osd and union-find. Earlier experiments included additional decoder variants. Their saved raw data is retained as historical evidence; current reports filter to the requested three. The study uses library implementations, with our code providing the experiment, adapters, checks and visualization.
## 6. What the literature contributes
The literature helps separate algorithmic complexity, throughput and latency. Complexity describes how work scales with problem size; throughput describes how much input can be processed per unit time; latency describes how long an answer takes to arrive. A decoder can have high throughput while an individual answer still has substantial latency. Real-time QEC also depends on queues and feedback deadlines, which our current service-time benchmark does not include.
Sparse Blossom provides context for fast matching-based decoding. Work on decoder speed-versus-accuracy trade-offs motivates reporting correctness alongside timing. Litinski's surface-code resource model provides context for using approximately d code rounds as a logical time unit. These papers guide the questions and definitions; the current script is not an exact numerical reproduction of a published latency curve.
I should explain a reported latency together with its code distance, round count, noise model, decoder settings, implementation and hardware. Comparing a CPU timing directly with a specialized hardware result without those details would not establish that one algorithm is inherently faster.
## 7. Results and checks so far
The earlier comparison dataset contains 36,000 decoder calls: 6,000 sampled inputs evaluated by six decoder variants. It used distances 3, 5 and 7, rounds equal to distance, two noise levels (0.001 and 0.003), two seeds and 500 inputs per configuration/seed. The refreshed report displays the requested three decoders from that historical dataset. Refreshing the display does not create fresh measurements.
After the decoder restriction and audit changes, a new smoke run used 50 inputs with each of the three active decoders, for 150 decode calls. Twenty-one automated tests passed. They check selected correction cases, zero-noise behavior, shared inputs, decoder output consistency, probability-graph arithmetic, preservation of outliers and DAG construction. These checks support the tested behavior; they do not prove every possible input or library implementation is correct.
The audit added a check that an LDPC correction's logical projection matches its returned prediction. Matching outputs are also cross-checked. Error-model conversion preserves joint effects and distinguishes equal detector patterns with different logical effects. The failure definition includes either an unresolved syndrome or an incorrect logical prediction; these counts can overlap.
The CDF includes calls that returned an incorrect answer. A fast return is therefore not automatically successful error correction. Timing and failure statistics must be discussed together. Report-control tests passed in a simulated DOM; this is separate from manual checking of the rendered browser layout.
The benchmark DAG results are: Adder — 10 qubits, 142 operations, 197 dependency edges, depth 99; Ising — 10 qubits, 52,834 operations, 52,914 edges, depth 7,624; Shor — 5 qubits, 65 operations, 90 edges, depth 51. These depths use unit operation costs, not hardware logical-cycle durations. The supplied files contain no measurements. Their filenames do not by themselves prove an encoded fault-tolerant implementation.
## 8. Why the benchmark circuits became DAGs
The latency distribution tells me how long a decode call may take. The benchmark tells me where work could wait. A directed acyclic graph, or DAG, captures the order constraints: nodes represent operations and an arrow A to B means B depends on A. Operations on separate wires can remain parallel.
parse_benchmarks.py loads the supplied OpenQASM 2 files with Qiskit and tracks the preceding operation on every quantum and classical wire. A two-qubit gate depends on the preceding work on both operands. It preserves source order on shared wires without performing commutation optimization, synthesis or gate decomposition.
For example, H on q[0] and X on q[1] can run in the same abstract layer. A following CX on both qubits must wait for both. A T on q[0] after that must wait for CX. Four source operations therefore have a unit-cost dependency depth of three.
Our explicit dependencies are checked against Qiskit's native DAG, and the parser checks acyclicity, operation counts, operands and depth. Unsupported operations are rejected explicitly. Each benchmark exports full JSON, node and edge CSVs, and Graphviz DOT. The PNG preview displays only the first 45 operations; the full DAG is preserved in the data files. Source hashes connect the exports to the unchanged QASM inputs.
## 9. Translate microseconds into the proposed logical time unit
The meeting's modeling convention is one logical cycle = d syndrome-extraction rounds. With an assumed round duration tau_SE = 1 microsecond, one logical cycle lasts d microseconds. Thus a measured decoding latency x microseconds becomes y = x / (d × tau_SE) logical cycles. At d = 15, 30 microseconds corresponds to two modeled logical cycles.
This conversion changes the unit; it does not change the measured workload. A distance-5 measurement divided by 15 is not a distance-15 measurement. We need distributions measured at the chosen distance and round count. Likewise, a dependency layer has not yet been assigned a physical duration, and not every logical gate universally lasts exactly d rounds.
## 10. What is still needed before claiming stalls or slowdown
The next stage is to combine compatible latency samples with the benchmark dependencies and compare an ideal schedule with a delayed schedule. Requiring decoding after every gate would be an explicit workload assumption. Some gates can proceed using tracked correction information; immediate feedback requirements depend on the operation and protocol.
We still need to specify how much decoding overlaps existing gate time, where fractional-cycle remainders accumulate, how parallel branches share decoder resources, and how a completion-percentile setting is used. Sampling a distribution, choosing one percentile and imposing a timeout are different experiments.
The typed notes use y > 1 and the photo uses y >= 1. Exactly filling an available cycle does not necessarily require an extra cycle. That boundary and the accumulation rule need a clear definition before implementation. A stall means waiting while preserving the computation, potentially continuing QEC; it is not insertion of an arbitrary H or S gate.
No stall simulator, magic-state factory simulator or final ideal-versus-delayed speedup/slowdown result has been produced yet. The current contribution is the measured-latency workflow, its correctness checks and reports, and the verified benchmark dependency graphs.
## 11. Walk through the files in this order
Start with qec_study/START_HERE.md to see the project entry points. Then read latency_study.py to follow configuration, input sampling, timing and statistics. Read decoder_adapters.py to understand how the three decoders are configured and how their answers are checked. Read report_view.py for the plots and refresh_report.py for regenerating the presentation from saved measurements.
Next read parse_benchmarks.py to see how the supplied circuits become dependency graphs. Compare an input in benchmarks/ with its nodes.csv, edges.csv and dag.json under results/benchmark_dags/. Use the preview for orientation and the complete exports for actual analysis. The verification/ folder contains checks; it is part of the evidence for the code, not another decoder experiment.
The report under results/decoder_comparison/ is the historical comparison display. results/audit_smoke/ contains the small fresh three-decoder run. qec_study/notes/AUDIT_AND_DAG_GUIDE.md contains the more technical audit notes. Older material below this walkthrough is retained as research history and may describe superseded decoder choices.
## 12. A short explanation I can give my PI
I am studying how classical decoder latency could introduce waiting into an error-corrected quantum computation. I built a workflow that generates noisy QEC inputs, sends the same inputs to different library decoders, measures each decode call and checks its logical answer. I plot cumulative completion probability against latency so I can see both typical runtimes and the slow tail. The active comparison now uses MWPM, BP+OSD and union-find.
I also parsed the supplied Adder, Ising and Shor circuits into dependency DAGs and checked those graphs against Qiskit. Those graphs provide the ordering constraints for the next stage. I have not yet claimed a circuit slowdown: next I need to combine latency distributions measured at the intended distance with a clearly defined overlap and stall model. Under our proposed d-round time convention, I convert microseconds into logical cycles by dividing by d times the round duration.
## References to revisit
Qiskit OpenQASM parser: https://quantum.cloud.ibm.com/docs/en/api/qiskit/qasm2
Qiskit circuit-to-DAG conversion: https://quantum.cloud.ibm.com/docs/en/api/qiskit/converters
Litinski, A Game of Surface Codes: https://quantum-journal.org/papers/q-2019-03-05-128/
Decoder speed/accuracy trade-offs: https://arxiv.org/abs/2310.15313
Sparse Blossom: https://arxiv.org/abs/2303.15933
## Earlier research notes and meeting material
The material below is retained for reference. The walkthrough above describes the current project scope and distinguishes completed work from the proposed next stage.

Topics:
Quantum error correction and syndrome measurements.
Quantum decoders.
Decoder latency.
What “nondeterminism” or variability means in decoding.
Using Stim to simulate error-correction circuits.


Noise affects physical qubits
            ↓
Error-correction checks collect information
            ↓
The check results produce a syndrome
            ↓
A classical decoder interprets that syndrome
            ↓
The decoder predicts a correction or logical effect
            ↓
We evaluate its accuracy and how long it took


2. Why quantum error correction is needed
Real qubits experience noise. Gates, measurements, initialization, and simply waiting can introduce errors. Quantum error correction spreads quantum information across several physical qubits so we can detect and correct some errors.  A physical qubit is an actual qubit in the device. A logical qubit is the protected quantum information encoded across a group of physical qubits. It is not an additional physical qubit somewhere else. For example, a code might use several physical qubits to represent one logical qubit. The extra qubits and measurements provide protection. Error correction must preserve the quantum information, including its superposition. Therefore, the system measures carefully chosen relationships between qubits rather than directly reading the stored logical value.







| Symbol or term | Meaning |
| 0⟩,1⟩ | The zero/one basis state of a qubit |
| ψ⟩ | A general quantum state |
| α, β | Amplitudes describing a superposition |
| I | Identity operation: leave the qubit unchanged |
| X | Bit flip |
| Z | Phase flip |
| Y | Combined bit-flip and phase-flip behavior, up to an overall phase |
| ⊗ | Tensor product: combine operations on different qubits |
| CX or CNOT | Flip a target qubit conditioned on a control qubit |
| Ancilla | A helper qubit, often used to extract a check result |


*Cover Again
A qubit can have the state:
α|0⟩ + β|1⟩
The amplitudes are not themselves probabilities. Measuring in the standard basis gives probabilities |α|² and |β|².
A bit flip exchanges |0⟩ and |1⟩. A phase flip changes the relative sign:
α|0⟩ + β|1⟩ → α|0⟩ − β|1⟩
That sign affects later interference, even though immediate standard-basis measurement probabilities are unchanged.

 is the amplitude for 0 → probability of measuring 0 is .
 is the amplitude for 1 → probability of measuring 1 is .

The three-qubit repetition code
The repetition code is a simple way to understand checks and syndromes.
Its logical basis states are:
Logical 0 → |000⟩
Logical 1 → |111⟩
An encoded superposition is:
α|000⟩ + β|111⟩
This is one encoded quantum state, not three independent copies.?
We measure two checks:
Do the left and middle bits agree?
Do the middle and right bits agree?
These checks do not distinguish 000 from 111, so they do not directly reveal the logical value.
Using 0 for agreement and 1 for disagreement:
| Error, assuming at most one bit flip | Syndrome | Chosen correction |
| None | 00 | None |
| Left qubit flipped | 10 | Flip left |
| Middle qubit flipped | 11 | Flip middle |
| Right qubit flipped | 01 | Flip right |

The collected results are the syndrome. The rule that turns the syndrome into a correction is a small decoder.
This code handles a single bit flip under these assumptions. It does not protect an arbitrary quantum state against both bit and phase errors.

A stabilizer generator is one of the basic checks defining a code.
For the repetition code:
ZZI → check the left pair
IZZ → check the right pair
The equation
P|ψ⟩ = |ψ⟩
means the state has check result +1 for the observable P.
The code space is the collection of states that satisfy all the checks. A state can pass every check while still being a superposition.
Two operations commute when AB = BA. They anticommute when AB = −BA. A Pauli error that anticommutes with a check flips its result.
For n physical qubits and r independent, consistent stabilizer generators:
Number of logical qubits: k = n − r
Code-space dimension: 2^k
The notation [[n, k, d]] means:
n: physical data qubits.
k: logical qubits.
d: code distance.
Code distance is the smallest number of qubits on which a nontrivial logical Pauli operator can act.

The decoder can choose the wrong correction:4

Start:                  000
Left and middle flip:   110

For 110:
The left pair agrees.
The right pair disagrees.
The syndrome is 01.
But 001, caused by a single right-qubit flip, also produces 01.

A decoder can only identify the syndrome, not the actual error history. If it assumes a single error is more likely, it flips the right qubit.

EX: 110 → 111 (The checks would now pass but the logical value has changed from zero to one. This is now a logical failure.)
- Different errors can produce the same syndrome.
- Passing the checks does not guarantee that the logical information is correct.
A correction does not always need to undo the exact physical error. It must preserve the intended logical information. Different physical corrections can have the same logical effect.

Surface Codes:

A surface code arranges data qubits and error checks on a two-dimensional layout.
It uses both:
- Z-type checks, which detect X-type bit errors.
- X-type checks, which detect Z-type phase errors.
Many checks involve four nearby data qubits; boundary checks can involve fewer.
When errors occur, nearby checks can change their results. The pattern provides clues that a decoder interprets.
Certain error chains crossing between appropriate boundaries can implement a logical error without triggering checks. Increasing the code distance increases the minimum size of such a logical operator, generally requiring more physical qubits.
For a distance-d code, ideal decoding can correct arbitrary errors on up to floor((d−1)/2) data qubits. Real experiments must also account for faults in measurements and gates.
8. Syndrome versus detection event
A syndrome describes error-check results. In repeated error correction, comparing results across time is useful.
Suppose one check reports:
Round:   1  2  3  4
Result:  0  0  1  1
The change between rounds 2 and 3 signals a possible error.
In Stim, a detector specifies a combination of measurements whose parity should be predictable without noise. A detection event occurs when that parity differs from its expected value.
Comparing consecutive rounds is a common detector construction, but detectors can involve other combinations of measurements too.
A detector output of:
0 means the expected parity was observed.
1 means a detection event occurred.
A 1 does not mean “this specific qubit is definitely wrong.” It is a clue, potentially caused by a data error, a measurement error, or another circuit fault.

Quantum Decoder:

A quantum decoder is a classical algorithm that processes syndrome or detection-event information.
Depending on its interface, it may output a correction, an error estimate, or a prediction of which logical measurement outcomes were flipped.
PyMatching implements minimum-weight perfect matching, or MWPM.
At a high level:
- Detection events become nodes in a graph.
- Possible error mechanisms connect nodes or boundaries.
- Weights encode how likely those error mechanisms are.
- The decoder selects a low-weight explanation consistent with the observed events.
Boundary connections matter: a detection event does not always need to pair with another observed event.
MWPM is not guaranteed to identify the true physical error. Its performance depends on the code and noise model.

Latency is the time a decoding request takes to produce a result.
Throughput is how much decoding work the system completes per second.
They answer different questions:
Latency:    How long must this request wait?
Throughput: How many requests can the system handle?
A pipelined decoder may take several rounds to finish one request while still accepting new work every round. Therefore, latency longer than one error-correction round does not automatically imply a growing backlog.
A backlog occurs when the sustained processing capacity cannot keep up with incoming work.
Latency still matters when a later operation needs the decoded result before proceeding. Some corrections can be tracked or deferred, while certain dependent operations must wait.
A more accurate decoder is not always the better architectural choice if its delay creates excessive waiting and additional errors.
11. What “decoder nondeterminism” could mean
This phrase needs clarification because several different effects can look like variability.
| Effect | What varies? | Example |
| Random physical noise | Decoder input | Different trials produce different syndromes |
| Ambiguous syndrome | Possible explanations | Two error patterns produce the same check results |
| Input-dependent runtime | Work needed | Different syndrome patterns take different times |
| Timing jitter | Measured elapsed time | One repeated input runs slower because the CPU was interrupted |
| Randomized decoding | Chosen answer or execution path | An algorithm intentionally uses random decisions |

Ambiguity does not automatically make the decoder’s output random. A deterministic tie-breaking rule can choose the same answer every time.
For a fixed input and configuration, ordinary PyMatching use is generally expected to give a repeatable answer. Measured runtime can still fluctuate.

T or RZ gates produced through magic states, factories and cultivation

process: in producing and consuming magic states, it creates a lot of non-determinism

Factories take a lot of time to produce good T gates

Multiple points of failure in consuming and producing
Consuming produces a 50 percent failure rate

Producing T gates can create a stall
Introduce more sources of non determinism

How decoders handle i/p complexity and see the syndrome count to logical cylces/time to decode count.

Research notes: magic states, nondeterminism, and decoder latency
The original goal is to understand how producing and consuming magic states introduces variable timing into fault-tolerant quantum computation, and how decoding contributes to that timing.
T gates, RZ gates, and magic states
T gates can be implemented by consuming prepared magic states. T is equivalent to  up to a global phase. Other  angles may require a sequence of T gates or a different rotation-state protocol, so their resource requirements depend on the implementation.
Magic-state factories and cultivation prepare states with sufficiently low error. Their costs include physical qubits, error-correction rounds, and classical processing.
Sources of nondeterminism
Production protocols can reject an attempt when detected errors indicate that its output should not be used. Repeated attempts create variation in when usable states become available. The rejection probability and attempt duration depend on the protocol and noise model.
Consumption also involves measurement-dependent branches. In standard ideal T-state injection, approximately half of the outcomes require an S correction. This is a correction branch, not a 50% gate failure rate. The decoded measurement result must be available before any operation that depends on it.
These effects should be tracked separately:
Rejected production attempts.
Undetected errors in accepted magic states.
Waiting for an available magic state.
Waiting for a decoded measurement result.
Incorrect logical decisions from decoding.
How stalls can occur
A computation can stall when it needs a magic state and its buffer is empty. More factories or larger buffers may reduce shortages, at additional resource cost.
A dependent operation can also wait for decoding and feedforward. Whether a correction branch creates an actual stall depends on the circuit schedule and how the architecture handles corrections.
The research question is therefore not only how long a factory or decoder takes on average, but also how variable those times are and how often they exceed the available timing budget.
Decoder input complexity
The decoder receives syndrome information and infers a correction. Several input properties can affect its work:
Code distance and total number of detector bits.
Number of syndrome-extraction rounds.
Number of active detection events.
Locations and connectivity of those events.
Decoder algorithm, implementation, and hardware.
Two syndrome patterns with the same number of detection events can require different decoding times. Detection-event count also does not directly equal the number of physical errors.
Decoder timing quantities
| Quantity | Meaning |
| Acquisition delay | Time to collect the measurements needed for a decision |
| Transport and preprocessing | Time to form and deliver decoder inputs |
| Queue delay | Time waiting for decoder resources |
| Decoder service time | Time spent processing an available input |
| Streaming response latency | Time from arrival of the final required input to the decoded answer |
| Feedforward delay | Time to deliver and use the answer |
| End-to-end feedback latency | Total delay between explicitly defined measurement and action endpoints |

Throughput measures how quickly inputs can be processed sustainably. It differs from latency: a pipelined decoder may keep pace with incoming syndrome rounds while each answer arrives several rounds later.
Average timing alone is insufficient. Percentiles and unusually slow cases matter because they can cause missed timing budgets and queues. For example, Caune et al. report mean decoding time below 1 μs per round alongside a 9.6 μs decoding response for nine measurement rounds.

Comparison of relevant papers
| Paper | Main contribution | Relevance to our project |
| Delfosse et al., “How to choose a decoder for a fault-tolerant quantum computer? The speed vs accuracy trade-off” | Studies runtime distributions, decoding accuracy, and stopping-time choices | Closest starting point for the whiteboard graph and its connection to logical-operation delays |
| Maurya et al., arXiv:2406.17995 | Studies shared decoder resources, scheduling, and variable latency | Connects slow decoding cases to resource demand and computation stalls |
| Higgott and Gidney, “Sparse Blossom” | Introduces the efficient matching implementation used in PyMatching | Explains our decoder’s algorithm and provides context for its speed and scaling |

Paper 1: the proposed reproduction target
Delfosse et al. treat decoding time as a random variable that depends on the fault configuration, code distance, and physical error rate.
Figure 2(a) presents a PyMatching runtime distribution for a distance-29 surface code with 29 syndrome-extraction rounds. Stim generates the inputs, while the timing excludes fault and syndrome generation. Figure 2(b) compares mean runtime and runtime percentiles across code distances. The paper also examines how decoding delay and stopping-time choices affect logical computation. Section 3 and Figure 2
This is a close conceptual match to the whiteboard: many syndrome samples are decoded, their runtimes are collected, and the distribution is plotted. It has not been established that this was the exact paper behind the sketch.
Paper 2: why the distribution matters
In the author-hosted version of Maurya et al., Section 7.4 and Figure 17 examine decoder tail latencies. Figure 17(a) shows a measured PyMatching latency density histogram at distance 9 and physical error rate 0.1%. The authors approximate that distribution with a log-normal model and separately use modeled latencies in scheduling experiments.
The relevant lesson is that slow tasks keep decoding resources occupied longer, affecting scheduling and required decoder capacity. The measured software distribution and the simulated hardware-latency model must be distinguished. Paper, Figure 17
Paper 3: understanding PyMatching
Sparse Blossom explains the matching implementation used by PyMatching. It reports processing below 1 μs per syndrome-extraction round for distance-17 surface-code circuits under specified noise and CPU conditions.
This is a normalized processing-time result, rather than complete feedback-loop latency. It helps explain why decoder implementation, circuit size, noise, and hardware must accompany every timing comparison. Sparse Blossom
Decoders differ in how accurately they infer errors, how their workload grows, and how predictable their processing time is. For your project, that last characteristic matters because two syndrome inputs can take different amounts of time to decode.
A decoder takes syndrome information and estimates a correction or logical-frame update. It does not necessarily reconstruct the exact physical error.
Here are the main families:
| Decoder | How it works | Main characteristics | Timing behavior |
| Minimum-weight perfect matching (MWPM) | Connects detection events through a weighted graph, choosing a minimum-weight explanation | Established surface-code baseline; uses an explicit error model | Work depends on graph size and syndrome pattern; difficult inputs can take longer |
| Union-find / clustering | Grows and merges clusters of detection events, then constructs corrections | Designed for efficient processing; well suited to parallel hardware | Often fast, but cluster growth and merging still introduce input-dependent work |
| Belief propagation (BP) | Iteratively exchanges probability estimates between error variables and checks | Natural fit for quantum LDPC codes; supports parallel message updates | Depends on iteration count and convergence; fixed iteration limits bound the work |
| BP with ordered-statistics decoding (BP+OSD) | Uses BP first, then searches for a syndrome-consistent answer when needed | Addresses some BP convergence problems | The fallback search can create a substantial slow tail |
| Neural-network decoder | Learns a mapping from syndrome histories to corrections or logical outcomes | Requires training; accuracy and speed depend strongly on model architecture | A fixed network can have relatively predictable inference work; communication and batching still matter |

These are algorithm families. CPU, GPU, FPGA, and ASIC describe the implementation hardware, so “FPGA decoder” alone does not identify the decoding method.
For example, union-find’s original algorithm has almost-linear computational complexity. BP has convergence difficulties associated with quantum-code degeneracy and short graph cycles, motivating approaches such as guided decimation and OSD postprocessing.
Published timing results need their measurement definitions attached:
| Implementation | Reported timing | What the number means |
| PyMatching sparse blossom, CPU | Below 1 μs per extraction round, distance 17, at 0.1% circuit-level depolarizing noise | Processing time normalized per round, for the stated benchmark—not a complete feedback-loop latency. Paper |
| Local Clustering Decoder, FPGA | Below 1 μs per round through distance 17 in the tested settings | Time to decode a  window divided by . The reported timing excludes the adaptivity engine’s execution time. Paper |
| Programmable neural decoder, FPGA | 197 ns at distance 5; 1.136 μs at distance 7 | Reported decoder latency for configurations taking  syndrome-measurement rounds. These are specific network/hardware results. Paper |
| Integrated neural decoder, FPGA, distance 3 | 124 ns neural decoding; 550 ns closed-loop latency | Separates neural computation from the larger control-loop delay; reported in a 2026 preprint. Paper |

These numbers are not a ranking: the code distances, noise models, input windows, hardware, and timing endpoints differ.
Neural decoders also vary considerably. A compact FPGA network and a large transformer are very different systems. The original AlphaQubit paper prioritized decoding accuracy rather than inference speed. Its fixed architecture makes runtime independent of syndrome density, whereas matching’s workload increases with noise in the authors’ comparison.


1. What the decoder receives and returns
The quantum circuit repeatedly measures error checks. From these measurements, we construct detection events—unexpected changes in check parity.
The decoder uses this information and an error model to estimate a correction or logical-frame update. Different physical errors can produce the same syndrome, so explaining the syndrome does not guarantee a correct logical outcome.
2. The two meanings of “syndrome count”
| Quantity | Meaning |
| Number of syndrome samples | Number of experimental trials contributing to a histogram bin |
| Active detection-event count | Number of nonzero detector bits within one sampled input |

The whiteboard is currently interpreted as number of syndrome samples versus decoding time. The second quantity helps investigate input complexity.
3. Why some inputs take longer
Runtime can depend on code distance, extraction-round count, event density, event locations, graph connectivity, decoder implementation, and hardware.
For example, two inputs containing ten detection events may require different processing because those events have different spatial and temporal arrangements. Event count alone is therefore an incomplete measure of complexity.
4. Decoder characteristics
| Family | Basic approach | Timing characteristic |
| MWPM / PyMatching | Finds a minimum-weight explanation connecting detection events | Processing work varies with the input |
| Union-find / clustering | Grows and merges clusters, then constructs corrections | Efficient and parallelizable; cluster processing still varies |
| Belief propagation | Iteratively updates estimates of error probabilities | Runtime depends on iteration count and convergence |
| BP with OSD | Adds a search stage to help resolve difficult cases | Fallback processing can produce slow cases |
| Neural decoder | Applies a trained model to syndrome information | Fixed architectures can offer predictable computation, with training and hardware tradeoffs |

Your implementation currently evaluates PyMatching only. It has not experimentally compared these families.
5. Latency versus throughput
Decoder service time: time spent decoding an available input. This is what our benchmark measures.
Queue delay: time waiting for decoder resources.
Streaming response latency: delay from the final required input arriving until the answer is available.
Feedforward delay: time to deliver and use that answer.
Throughput: how much syndrome data the system can process sustainably.
A decoder can keep pace with incoming data while its individual answers still arrive several rounds later. “Below 1 μs per round” does not automatically mean “a complete correction is returned within 1 μs.”
6. Why the slow tail matters
The average describes typical cost, but unusually slow samples can delay dependent operations or occupy shared resources.
Useful measurements include the median, p95, p99, and fraction exceeding a specified budget. The largest observed runtime is not a proven worst-case bound. Reliable estimates of rare timing events require substantially more sampling than estimates of typical runtime.
7. The literature to discuss
| Reading | Focus |
| Delfosse et al., Section 3 and Figure 2 | Runtime distributions, percentiles, and the connection between decoding delay and logical computation |
| Maurya et al., Section 7.4 and Figure 17 in the linked version | Measured latency distributions, modeled slow tails, and decoder scheduling |
| Higgott and Gidney, Sparse Blossom | PyMatching’s matching algorithm and processing-speed benchmarks |

For each, identify what input was decoded, what interval was timed, what hardware was used, and how correctness was evaluated.
8. What our experiment actually establishes
The expanded run used distances 3, 5, and 7; extraction-round counts 3, 10, and 30; three seeds; and 500 shots per seed per configuration.
That gives 13,500 shots across nine configurations, with 173 logical failures in total. The pooled failure fraction is not one code’s error rate because the configurations differ.
All sampled corrections passed the syndrome-consistency check, and individual predictions agreed with batch decoding. Four additional automated correctness controls passed.
The timing is the median of five repeated decoding calls after warmup. It excludes sampling, decoder construction, communication, queues, and controller feedback. The interactive browser behavior remains manually unverified.
9. Logical-cycle conversion
Our illustrative convention is:


With a 1 μs round and distance 5, two steps correspond to 10 μs. This is a reference assumption, not a measured gate duration. The PI should confirm whether this is the appropriate unit for the intended graph.
10. Connection to magic states
Production rejection can make magic-state availability variable. An empty buffer can stall a consumer. Decoding and feedforward can also delay operations that depend on measurement outcomes.
The approximately 50% S-correction branch in ideal T-state injection is not a 50% gate failure rate. Factory rejection, decoder logical failure, and waiting for a correction decision are separate effects.

New graph: x-axis was decoder latency
The y-axis was the probability that some syndrome will have a decoder latency

[Embedded image: see live Google Doc]

-try to write up a script: given a type of decoder QEC code, it will produce the graph above; how many types of syndrome produce this type of decoder latency
Decoder latency study — meeting notes
Research objective
Investigate how different QEC decoders respond to syndrome inputs, focusing on both processing time and correction accuracy. Generate the probability-versus-latency graph discussed in the meeting and connect selected points to the underlying syndrome samples.
QEC stands for Quantum Error Correction. A decoder processes error-check information and estimates a correction or logical-frame update.
Interpretation of the requested graph
The main graph is an empirical cumulative distribution:


X-axis: measured decoder processing time.
Y-axis: fraction of sampled inputs that returned an answer by that time.
Each curve: a decoder implementation under a fixed QEC configuration.
For example, a curve reaching 0.9 at 20 μs means 90% of sampled calls returned within 20 μs. The graph includes unsuccessful answers, so timing must be considered alongside correction accuracy.
The curves are calculated directly from observations. Their shapes are not forced to match the whiteboard sketch.
What defines a QEC configuration
A configuration specifies the physical experiment: code family, code distance, extraction-round count, and noise model.
For example, surface-z_d5_r5_p0.001 means:
Rotated surface-code memory testing the logical Z observable.
Code distance 5.
Five syndrome-extraction rounds.
Noise parameter 0.001, or 0.1%, for the specified noise channels.
The noise parameter is not the overall logical failure probability. Extraction rounds are also different from logical-gate cycles.
Implementation and experimental method
Stim generates noisy circuit samples and their detection-event patterns. The same inputs are supplied to every selected decoder.
Each decoder receives the syndrome input and an error model. The simulated logical outcome is held back and used afterward to check its answer.
After a separate warmup, one decoding call is timed per input. Decoder order rotates across trials to reduce systematic ordering bias.
The timed interval includes the Python adapter and work required to return logical-flip predictions. Input generation, decoder construction, correction inspection, and correctness checks occur outside that interval.
Decoder options tested
Standard minimum-weight perfect matching.
Correlated minimum-weight perfect matching.
Belief propagation.
BP with ordered-statistics decoding.
Generalized union-find with cluster inversion.
Belief-find: BP with a cluster-inversion fallback.
The algorithms come from PyMatching and LDPC. The project code connects these implementations, runs the experiment, records results, and produces the report.
These are specific software implementations and settings; their results should not be generalized to every decoder in each family.
Correctness checks
Two different properties are checked:
Whether the proposed correction explains the observed syndrome.
Whether its predicted logical flip agrees with the simulated outcome.
An unresolved syndrome or an incorrect logical prediction counts as a failed sample. These categories can overlap.
This is particularly important for BP, which can reach its iteration limit without resolving the input. A fast incomplete answer is not counted as successful.
Work completed
The saved comparison covers:
Distances 3, 5, and 7.
Extraction rounds equal to distance.
Noise parameters 0.001 and 0.003.
Two sampling seeds.
500 trials per seed and physical configuration.
Six decoder options.
This gives 6,000 sampled trials and 36,000 timed decoder calls. Binary syndrome patterns may repeat.
Thirteen automated tests pass, covering probability calculations, shared inputs, known corrections, zero-noise controls, error-model translation, unresolved BP results, and retention of timing outliers.
How to use the report
The report contains three complementary views:
| View | Purpose |
| Cumulative probability curves | Compare the fraction of answers returned by each time |
| Latency histogram | Count sampled occurrences within time intervals |
| Input-complexity scatter plot | Examine detection-event count versus processing time |

The default logarithmic latency scale separates microsecond and millisecond behavior without removing observations. Individual samples can be selected to inspect their patterns, corrections, and outcomes.
Current limitations
The experiment measures offline CPU service time, not complete hardware feedback latency.
Acquisition, queueing, transport, and feedforward delays are excluded.
Timing depends on hardware, software overhead, caching, and operating-system activity.
Zero observed failures does not prove zero failure probability.
The largest observed time is not a proven worst-case bound.
The current graph counts sampled occurrences, not distinct syndrome types.
Magic-state production, buffering, and scheduling stalls are not modeled.
The experiment is literature-informed, but is not yet an exact reproduction of a published methodology.
Browser rendering still needs manual verification.
Literature identified
Delfosse et al., How to choose a decoder for a fault-tolerant quantum computer? — runtime distributions and speed–accuracy tradeoffs.
Maurya et al., arXiv:2406.17995 — latency tails, scheduling, and decoder resource demand.
Higgott and Gidney, Sparse Blossom — the matching implementation underlying PyMatching.
Questions for the PI
Does “syndrome types” mean sampled occurrences or distinct binary patterns?
Is the cumulative probability interpretation the intended graph?
Which paper and configuration should be the reproduction target?
Should the next stage focus on software processing time or streaming response latency?
Next steps
Clarify the target quantity, repeat independent timing sessions, examine distinct patterns and their repeated timing behavior, and align the circuit, noise model, and measurement procedure with the selected paper.


D round of se is a pnp; the current model is 1 us and superconducting sc is 1 round of SE(Syndrome round encoding/executing idr-fgure that out), so convert mine by multiplying by a factor or divide by D

Percentage completion to probability

X us decoding to y logical cycle

If y > 1 logical cycle, then another gate has been added, a stall has been added

Y logical cycles compares to one logical cycle

Quantum universal gate sets ( clifford + T ( H,S,T gates)
Cliff + ccz -> ccz can be converted to T

Knobs:
	1. % of decode completion -. 100%
	2. D = 15|25|7 15 can be used
	3. Type of decode

Add new stall when you cumulatively hit y >1
 Decode happens at every single gate

Convert benchmarks DAGs

Parse benchmarks into DAGS

For each gate,
Choose decode, choose distance
1. Sample from latency distribution(latency in microsecond for  a single syndrome)
2. Convert to logical cycles
3. Keep adding logic cycles until it reaches 1 logical cycle ( means stall or dummy cycle)
4. Compare final number of cycles with ideal run
A vs B: zero delay vs true delay

Mwpm, bp-osd, union find compile data, make nicely

##
Why is non determinism important PNP/
What decoders we targeted and why are decoders important
Goal is to include the decoder not determinism into the PNP model
Motivational data
why this experiment is important (motivation)
Result data
Each decoder (histrogram) of Latency vs number of samples



Task1: increase the sample sizes to 1million samples

Notes: 120 bits size
d= 15 surface code
d^2 = 225
15^3 bit string should be changed
