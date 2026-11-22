"""Turn measured decoder calls into a simple gate-delay experiment.

Read main() first: load matching measurements -> sample for every gate ->
accumulate fractional cycles -> compare with zero delay -> write CSV/LaTeX.
This is a specified accounting model, not a hardware feedback simulator.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DECODERS = ['mwpm', 'bp-osd', 'union-find']


def whole_cycles(values):
    """A full accumulated cycle counts at equality; tiny roundoff is ignored."""
    return np.floor(np.asarray(values) + 1e-9).astype(np.int64)


def schedule(nodes, delays, mode='dag'):
    """delays[gate, trial] contains extra decoding time in logical cycles.

    Each non-barrier gate costs one ideal cycle. Decoder work is additional
    (there is no overlap). In DAG mode, a gate waits for all predecessors;
    independent branches have unlimited parallel decoder capacity. In serial
    mode, every operation follows the preceding operation in the source file.
    We carry the fractional time, rather than round each gate separately.
    """
    delays = np.asarray(delays, dtype=float)
    if mode not in {'dag', 'serial'}:
        raise ValueError('Schedule must be dag or serial')
    if delays.ndim != 2 or len(nodes) != delays.shape[0] or delays.shape[1] < 1:
        raise ValueError('Need a gate-by-trial delay matrix')
    if not np.all(np.isfinite(delays)) or np.any(delays < 0):
        raise ValueError('Delays must be finite and nonnegative')
    finish = np.zeros_like(delays)
    ideal = np.zeros(len(nodes), dtype=np.int64)
    for i, node in enumerate(nodes):
        if node['id'] != i or any(p >= i or p < 0 for p in node['predecessors']):
            raise ValueError('DAG nodes must be in topological ID order')
        parents = [i-1] if mode == 'serial' and i else node['predecessors']
        cost = node['unit_duration']
        if cost not in (0, 1):
            raise ValueError('Only zero-cost barriers and unit operations supported')
        if not cost and np.any(delays[i]):
            raise ValueError('Barriers do not receive decode jobs')
        ready = np.max(finish[parents], axis=0) if parents else 0.
        ideal[i] = (max(ideal[parents]) if parents else 0) + cost
        finish[i] = ready + cost + delays[i]
    exact = np.max(finish, axis=0) if len(nodes) else np.zeros(delays.shape[1])
    baseline = int(max(ideal, default=0))
    # B discards the final sub-cycle remainder, as requested. 'exact' retains it
    # so users can also inspect continuous time or conservative ceiling counts.
    delayed = whole_cycles(exact)
    return baseline, delayed, exact


def latency_pool(records, decoder, distance, rounds, noise, code):
    """Never substitute a different distance or mix physical configurations."""
    rows = [r for r in records if r['decoder'] == decoder
            and r['distance'] == distance and r['rounds'] == rounds
            and math.isclose(r['noise'], noise, rel_tol=0, abs_tol=1e-12)
            and r['geometry_key'].startswith(code + '_')]
    if not rows:
        raise ValueError(f'No matching measured inputs for {decoder}, d={distance}, rounds={rounds}')
    times = np.array([r['decode_us'] for r in rows], dtype=float)
    if not np.all(np.isfinite(times)) or np.any(times < 0):
        raise ValueError('Invalid measured latency')
    return times, rows


def save_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def create_figures(pools, rows, folder):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    colors = ['#176b9c', '#c45c20', '#24835b']
    fig, ax = plt.subplots(figsize=(8, 3.5), layout='constrained')
    for decoder, color in zip(DECODERS, colors):
        x = np.sort(pools[decoder])
        ax.step(x, np.arange(1, len(x)+1)/len(x), where='post', label=decoder, color=color)
    ax.set(xlabel='Measured latency per complete syndrome input (microseconds)',
           ylabel='Completion probability', xscale='log', ylim=(0, 1.02))
    ax.grid(alpha=.2)
    ax.legend(loc='lower right')
    fig.savefig(folder/'latency_cdf.pdf')
    plt.close(fig)
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.4), layout='constrained')
    names = sorted({r['benchmark'] for r in rows})
    for ax, name in zip(axes, names):
        data = [next(r for r in rows if r['benchmark']==name and r['decoder']==d and r['schedule']=='dag') for d in DECODERS]
        ratios = [r['slowdown_median'] for r in data]
        low = [r['slowdown_median']-r['slowdown_p05'] for r in data]
        high = [r['slowdown_p95']-r['slowdown_median'] for r in data]
        ax.bar(range(3), ratios, color=colors, yerr=[low, high], capsize=3)
        ax.axhline(1, color='black', ls='--', lw=1)
        ax.set_xticks(range(3), DECODERS, rotation=25, ha='right')
        ax.set_title(name.split('_')[0].title())
        ax.set_ylabel('B / A (log scale)')
        ax.set_yscale('log')
        ax.grid(axis='y', alpha=.2)
    fig.savefig(folder/'slowdown.pdf')
    plt.close(fig)


def write_latex(args, summaries, inputs, folder):
    """Keep the report short: assumptions, inputs, DAG results, serial reference."""
    def table(mode):
        def cycles(value):
            return f'{value:,.0f}' if float(value).is_integer() else f'{value:,.1f}'
        lines = []
        for r in summaries:
            if r['schedule'] == mode:
                name = r['benchmark'].split('_')[0].title()
                lines.append(f"{name} & {r['decoder']} & {r['ideal_cycles_A']:,} & {cycles(r['delayed_median_B'])} & {cycles(r['stall_median'])} & {r['slowdown_median']:.2f} " + r'\\')
        return '\n'.join(lines)
    input_lines = '\n'.join(f"{r['decoder']} & {r['samples']} & {r['median_us']:.1f} & {r['p95_us']:.1f} & {r['p99_us']:.1f} & {r['failures']} " + r'\\' for r in inputs)
    template = r'''\documentclass[11pt]{article}
\usepackage[margin=0.8in]{geometry}
\usepackage{amsmath,booktabs,graphicx,hyperref}
\hypersetup{colorlinks=true,urlcolor=blue}
\setlength{\parindent}{0pt}
\setlength{\parskip}{6pt}
\begin{document}
\begin{center}
{\LARGE Decoder Latency and Gate Stalls}\\[6pt]
{\large A simple benchmark data report}\\[4pt]
9 November 2026
\end{center}
\section*{1. Question and model}
How many extra cycles appear when every gate receives a sampled decoder delay?
Run A has zero decoder delay. Run B uses measured MWPM, BP+OSD or union-find latency.
Both use the same circuit and the same gate-cost convention.

\textbf{Settings.} Rotated surface-code Z memory; $d=@@D@@$; $@@R@@$ SE rounds per input;
noise parameter $p=@@P@@$; $\tau_{\rm SE}=@@TAU@@\,\mu\mathrm{s}$.
One logical cycle is assumed to last
\[
\tau_L=d\tau_{\rm SE},\qquad y_i=\frac{x_i}{d\tau_{\rm SE}}.
\]
Here $x_i$ is sampled with replacement from measured decoding times for one
\emph{complete detection-event vector}, not one detector bit. The input comprises
all @@R@@ SE rounds. Each benchmark gate is assigned one such decode job.
This is a workload assumption, not a simulation of that gate's physical errors.

\textbf{Accumulation rule.} Every non-barrier operation has ideal cost one cycle.
Decoding is additional work with no overlap. In a serial chain,
\[
S_n=\sum_{i=1}^{n}y_i,\qquad
\text{stalls}=\lfloor S_n\rfloor,\qquad B=n+\lfloor S_n\rfloor.
\]
Fractions carry forward: $0.4+0.4+0.4$ gives one stall and a $0.2$ remainder.
Exactly $1.0$ adds one stall. A final remainder below one is retained in the raw
output but is not charged another whole stall. Continuous and ceiling totals
are also saved to avoid hiding this convention.

\textbf{DAG execution.} Independent branches remain parallel, with unlimited
decoder capacity. For gate $i$, with predecessors $P_i$ and gate cost $g_i$,
\[
a_i=\max_{j\in P_i}a_j+g_i,\quad
b_i=\max_{j\in P_i}b_j+g_i+y_i,
\quad A=\max_i a_i,\quad B=\lfloor\max_i b_i\rfloor.
\]
An empty predecessor maximum is zero. Barriers have $g_i=y_i=0$.
The model carries fractional timing through dependencies; it does not place a
physical feedback deadline at each gate. Stalls are $B-A$; slowdown is $B/A$.
\newpage
\section*{2. Measured decoder inputs}
\begin{center}
\small
\begin{tabular}{lrrrrr}
\toprule
Decoder & Inputs & Median ($\mu$s) & P95 & P99 & Failures\\
\midrule
@@INPUTS@@
\bottomrule
\end{tabular}
\end{center}
Failures count an unresolved syndrome or an incorrect logical answer. These times
remain in the latency distribution: finishing fast does not mean decoding correctly.
Failure counts here describe the memory experiment, not benchmark success probabilities.
Zero observed failures does not prove a zero underlying failure probability.

\includegraphics[width=\linewidth]{latency_cdf.pdf}

The CDF is $F(t)=P(T\leq t)$. For example, a height of $0.90$ means 90\% of measured
calls returned by that time. All observed times, including outliers, are retained.
The maximum observation is not a proven worst-case bound.

\textbf{Measurement scope.} One local CPU Python decode call after warmup,
including adapter and logical-projection work. Stim supplies the same sampled
inputs to all three decoders. Acquisition, transport, queueing and feedforward
are excluded. BP+OSD uses 30 min-sum BP iterations at most and OSD order zero;
union-find is the LDPC unweighted cluster-inversion implementation.

\textbf{Sampling.} Each circuit/decoder pair has @@TRIALS@@ resampled runs.
Every gate and run draws from the full empirical distribution independently.
The random seed is @@SEED@@. Common uniform ranks are used across decoders for
comparability. This models neither temporal correlations nor accuracy-conditioned
gate execution. No measured distance is relabeled as another distance.
\newpage
\section*{3. DAG results: zero delay versus sampled delay}
\begin{center}
\small
\begin{tabular}{llrrrr}
\toprule
Circuit & Decoder & A cycles & Median B & Median stalls & $B/A$\\
\midrule
@@DAG@@
\bottomrule
\end{tabular}
\end{center}
\includegraphics[width=\linewidth]{slowdown.pdf}

Bars show median slowdown. Error bars span the 5th to 95th percentiles of
resampled runs; these are simulation intervals conditional on the fixed measured
pool, not confidence intervals for hardware performance.

The ideal DAG depths are 99 (Adder), 7,624 (Ising) and 51 (Shor). Full circuits,
not the 45-operation previews, are scheduled. The gate counts are 142, 52,834
and 65 respectively. Gates on separate branches can proceed in parallel.
The ideal gate duration of one cycle is an assumption applied equally to A and B;
it has not been calibrated for individual H, S, T or CX operations.

\textbf{Tail sensitivity.} The maximum measured MWPM time was
@@MAX@@ $\mu$s, versus a median of @@MED@@ $\mu$s. Reusing this rare long
observation can strongly affect a large circuit. Its cause has not been diagnosed;
it is retained as an observation, not interpreted as inherent algorithmic cost.
Half-cycle medians in the tables arise from averaging the two middle integer runs.
\newpage
\section*{4. Serial reference and interpretation}
This reference follows source order with no parallel gate execution. It implements
the direct ``for each gate, keep adding fractions'' calculation.
\begin{center}
\small
\begin{tabular}{llrrrr}
\toprule
Circuit & Decoder & A cycles & Median B & Median stalls & $B/A$\\
\midrule
@@SERIAL@@
\bottomrule
\end{tabular}
\end{center}

\textbf{What we have learned.} This calculation connects measured software
latencies to reproducible cycle-accounting results. Differences reflect the
measured pools, circuit dependencies and stated timing assumptions. They do not
establish a universal hardware slowdown or guarantee a correct computation.

\textbf{What is not included.} No magic-state factory, injection-branch model,
finite decoder queue, gate-specific duration, decoding overlap or added syndrome
work during stalls is modeled. We do not add H or S as dummy gates. Failed
decodes do not trigger retries or aborts in this timing-only experiment.
The empirical pool is reused many times; resampling adds scheduling trials,
not new physical measurements. A 100\% completion choice would mean only the
maximum observed sample; this report instead samples the entire distribution.

\textbf{Files to inspect.} \texttt{qec\_study/stall\_study.py} implements the model.
\texttt{summary.csv} contains both schedules, cycle statistics and slowdown;
\texttt{runs.csv} contains individual runs. \texttt{gate\_trace.csv} shows every
gate for the first run, its sampled latency and serial fractional accumulator.
\texttt{manifest.json} records settings and source hashes. \texttt{report.tex}
is this report's editable LaTeX source.

\textbf{Reproduce from Research.} With the supplied default paths:
\begin{quote}\small\ttfamily
.\textbackslash.venv\textbackslash Scripts\textbackslash python.exe -B
qec\_study/stall\_study.py
\end{quote}
Change \texttt{--distance}, \texttt{--rounds}, \texttt{--noise} and
\texttt{--samples} together to select compatible measured data;
\texttt{--trials}, \texttt{--seed} and \texttt{--round-us} control the simulation.
\end{document}
'''
    for key, value in dict(D=args.distance, R=args.rounds, P=args.noise, TAU=args.round_us,
                           TRIALS=args.trials, SEED=args.seed, INPUTS=input_lines,
                           DAG=table('dag'), SERIAL=table('serial'),
                           MAX=f"{inputs[0]['max_observed_us']:,.1f}", MED=f"{inputs[0]['median_us']:,.1f}").items():
        template = template.replace('@@'+key+'@@', str(value))
    (folder/'report.tex').write_text(template, encoding='utf-8')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--samples', type=Path, default=ROOT/'results/stall_latency_d15/samples.json')
    p.add_argument('--dags', type=Path, default=ROOT/'results/benchmark_dags')
    p.add_argument('--out', type=Path, default=ROOT/'results/stall_study')
    p.add_argument('--code', default='surface-z', choices=['surface-z','surface-x','repetition'])
    p.add_argument('--distance', type=int, default=15)
    p.add_argument('--rounds', type=int, default=15)
    p.add_argument('--noise', type=float, default=.001)
    p.add_argument('--round-us', type=float, default=1.)
    p.add_argument('--trials', type=int, default=200)
    p.add_argument('--seed', type=int, default=20261109)
    args = p.parse_args()
    if args.distance < 3 or args.distance % 2 == 0 or args.rounds < 1 or args.trials < 1:
        p.error('Use an odd distance >=3 and positive rounds/trials')
    if not math.isfinite(args.round_us) or args.round_us <= 0 or not 0 <= args.noise <= 1 or args.seed < 0:
        p.error('Invalid round duration, noise or seed')
    args.out.mkdir(parents=True, exist_ok=True)
    records = json.loads(args.samples.read_text())['records']
    pools, input_stats = {}, []
    for decoder in DECODERS:
        times, rows = latency_pool(records, decoder, args.distance, args.rounds, args.noise, args.code)
        pools[decoder] = np.sort(times)
        input_stats.append(dict(decoder=decoder, samples=len(rows), median_us=float(np.median(times)),
            p95_us=float(np.percentile(times,95)), p99_us=float(np.percentile(times,99)),
            mean_us=float(np.mean(times)), max_observed_us=float(np.max(times)),
            failures=sum(r['decoder_failure'] for r in rows)))
    all_runs, summaries = [], []
    manifest = dict(parameters={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()},
        numpy=np.__version__, samples_sha256=hashlib.sha256(args.samples.read_bytes()).hexdigest(),
        empirical_inputs=input_stats, dag_sources=[],
        model='one-cycle gates + non-overlapping decode overhead; full-cycle floor accounting; unlimited DAG parallelism')
    metadata_path = args.samples.parent/'metadata.json'
    if metadata_path.exists():
        manifest['measurement_metadata'] = json.loads(metadata_path.read_text())
    paths = sorted(args.dags.glob('*/dag.json'))
    if not paths:
        raise ValueError('No exported DAGs found')
    trace_path = args.out/'gate_trace.csv'
    with trace_path.open('w', newline='', encoding='utf-8') as f:
        trace_fields = ['benchmark','decoder','gate_id','gate','latency_us','delay_cycles',
                        'serial_accumulated_delay','serial_new_stalls','serial_remainder']
        trace = csv.DictWriter(f, fieldnames=trace_fields)
        trace.writeheader()
        for path in paths:
            data = json.loads(path.read_text())
            nodes, name = data['nodes'], data['summary']['name']
            manifest['dag_sources'].append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            # Reinitializing to the same seed gives each decoder the same ranks.
            # Distinct benchmark streams avoid reusing an identical prefix.
            benchmark_seed = args.seed + int(hashlib.sha256(name.encode()).hexdigest()[:8],16)
            for decoder in DECODERS:
                rng = np.random.default_rng(benchmark_seed)
                pool = pools[decoder]
                delays = pool[rng.integers(len(pool),size=(len(nodes),args.trials))] / (args.distance*args.round_us)
                for i, node in enumerate(nodes):
                    if not node['unit_duration']:
                        delays[i] = 0.
                accumulated = 0.
                for node, y in zip(nodes, delays[:,0]):
                    before = int(whole_cycles(accumulated))
                    accumulated += float(y)
                    after = int(whole_cycles(accumulated))
                    trace.writerow(dict(benchmark=name,decoder=decoder,gate_id=node['id'],gate=node['gate'],
                        latency_us=float(y)*args.distance*args.round_us,delay_cycles=float(y),
                        serial_accumulated_delay=accumulated,serial_new_stalls=after-before,
                        serial_remainder=max(0.,accumulated-after)))
                for mode in ['dag','serial']:
                    ideal, delayed, exact = schedule(nodes, delays, mode)
                    if ideal == 0:
                        raise ValueError('Empty circuit cannot have a slowdown ratio')
                    stalls = delayed-ideal
                    for trial, (b, e) in enumerate(zip(delayed, exact)):
                        all_runs.append(dict(benchmark=name,decoder=decoder,schedule=mode,trial=trial,
                            ideal_cycles_A=ideal,delayed_cycles_B=int(b),stall_cycles=int(b)-ideal,
                            slowdown=float(b)/ideal,continuous_cycles=float(e),
                            ceiling_cycles=int(np.ceil(e-1e-9)),final_fraction=max(0.,float(e)-int(b))))
                    summaries.append(dict(benchmark=name,decoder=decoder,schedule=mode,trials=args.trials,
                        ideal_cycles_A=ideal,delayed_median_B=float(np.median(delayed)),
                        delayed_p05_B=float(np.percentile(delayed,5)),delayed_p95_B=float(np.percentile(delayed,95)),
                        stall_median=float(np.median(stalls)),slowdown_median=float(np.median(delayed/ideal)),
                        slowdown_p05=float(np.percentile(delayed/ideal,5)),slowdown_p95=float(np.percentile(delayed/ideal,95))))
                print(f'{name} / {decoder}: {args.trials} runs per schedule',flush=True)
    save_csv(args.out/'runs.csv', all_runs)
    save_csv(args.out/'summary.csv', summaries)
    save_csv(args.out/'latency_inputs.csv', input_stats)
    (args.out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    create_figures(pools, summaries, args.out)
    write_latex(args, summaries, input_stats, args.out)
    print(f'LaTeX report: {args.out / "report.tex"}')


if __name__ == '__main__':
    main()
