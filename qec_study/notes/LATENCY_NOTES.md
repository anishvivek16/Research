# Decoder latency and whiteboard graph

All commands below assume the VS Code terminal is in **Research**, two folders above this file.

The clarified graph is a histogram: x = decoding time, y = number of syndrome
samples in a time interval. One sample is a whole finite circuit experiment's
detection-event vector. Samples may contain identical patterns; counts are not
counts of distinct patterns, nonzero events, or individual QEC rounds.
Twenty bins are constructed per configuration. Bin membership counts are checked
against NumPy's histogram. Selecting a bar reveals the underlying samples.

## Timing convention for the two-cycle marker

Use a 1 microsecond QEC round as an illustrative parameter. Define one logical
time step as approximately d QEC rounds, following the lattice-surgery time-step
convention in [Litinski, A Game of Surface Codes](https://arxiv.org/html/1808.02892v3).
Thus two steps take 2*d*1 us: 6 us at d=3, 10 us at d=5, and 14 us at d=7.
The marker updates with distance. This is an architectural modeling convention,
not a universal logical gate duration or a deadline measured in the memory circuit.
The sweep's number of extraction rounds is a separate variable.

No earlier article was identified from the available recent chat listings. These
references were selected explicitly; their identity as the user's earlier reading
has not been established.

## Different quantities called latency

Define the start and end timestamp before comparing numbers from papers.

| Quantity | Meaning | Status in this code |
|---|---|---|
| Acquisition/window delay | Time spent collecting the measurements required for a decision | Not timed; circuit round count is recorded |
| Transport and preprocessing | Readout classification, detector-bit formation and communication to decoder | Not timed |
| Queue delay | Waiting for decoder resources behind previous work | Not modeled |
| Decoder service time | Time spent processing an available input | Timed Python decode call on a complete finite block |
| Streaming response/tail latency | Time from the last needed input arriving until the decision is available, possibly including backlog | Not measured |
| Controller/feedforward delay | Time to transmit and use a decoded result for the dependent operation | Not modeled |
| End-to-end feedback latency | Delay across the declared acquisition/readout, communication, decoding and feedback endpoints | Not measured |
| Tail statistics | p95/p99 or worst observed delay, rather than only average delay | CSV quantiles of per-sample medians only |

Throughput is a rate, not another latency. A pipelined system may sustain one
round per microsecond while its final decision arrives many microseconds later.
For a simple non-overlapping single-worker block model, mean service time below
the block arrival interval is a necessary stability condition; bursts can still
create queues. Parallel/windowed decoding has different resource and dependency
constraints. Dividing offline time by round count does not demonstrate streaming
operation or a bounded feedback latency.

In a serial model, an end-to-end delay could be written as acquisition + transport
+ queue + service + feedback. Real streaming stages overlap, so an actual system
needs timestamps and a dependency timeline instead of simply summing reported
latencies with different endpoints.

## Literature anchors

- [Caune et al.](https://arxiv.org/abs/2410.05202): an FPGA-based superconducting
  stability experiment reports mean decoding time per round below 1 us and a
  9.6 us decoding response for nine measurement rounds. This illustrates why
  throughput and response time must be reported separately. The setup is not
  equivalent to this rotated-memory PyMatching benchmark.
- [Google Quantum AI](https://www.nature.com/articles/s41586-024-08449-y): a
  distance-5 streaming experiment reports a 1.1 us QEC cycle and 63 us average
  decoder latency. Its latency starts at receipt of the last syndrome cycle,
  rather than at the start of acquiring the whole experiment. This is distinct
  from our complete-block service-time measurement.
- [PyMatching](https://pymatching.readthedocs.io/en/stable/): sparse-blossom
  implementation and benchmark methodology. Runtime depends on graph size,
  topology, event positions and density, as well as implementation and hardware.

## Connection to the original magic-state question

Factory rejection affects the distribution of supply times. An empty state buffer
can stall a consumer. A measurement-dependent T-injection correction can create
a decision dependency; whether it stalls the computation depends on the schedule
and the available frame-tracking/feedforward techniques. These are separate from
decoder service time and decoder logical failure probability.

The current histogram is the foundation for studying variable service times.
A future queue/scheduling experiment must add arrival times and controller
dependencies before attributing stalls or a logical clock rate to the decoder.
