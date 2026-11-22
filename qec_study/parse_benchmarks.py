r"""Parse OpenQASM 2 benchmarks into operation dependency DAGs, without scheduling.

Run from Research:
  .\.venv\Scripts\python.exe -B qec_study/parse_benchmarks.py benchmarks/adder_n10_ft.qasm

Qiskit reads QASM; we explicitly track the last operation on every wire so the
export is easy to inspect. A second construction using Qiskit's native DAG checks
that our exported dependencies agree. No gates are optimized or decomposed here.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

import networkx as nx
from qiskit import qasm2
from qiskit.converters import circuit_to_dag
from qiskit.dagcircuit import DAGOpNode

ROOT = Path(__file__).resolve().parent.parent
SUPPORTED = {'id','x','y','z','h','s','sdg','t','tdg','cx','cz','swap','ccx','ccz',
             'measure','reset','barrier'}
NON_GATES = {'barrier','measure','reset'}


def bit_labels(circuit):
    """Give each quantum/classical wire a readable label such as q[2] or c[0]."""
    labels = {}
    for register in list(circuit.qregs) + list(circuit.cregs):
        for index,bit in enumerate(register):
            labels[bit] = f'{register.name}[{index}]'
    return labels


def build_dag(circuit, name='circuit'):
    labels = bit_labels(circuit)
    nodes, edges = [], {}
    previous_on_wire = {}
    finish = {}
    critical_parent = {}

    for node_id,instruction in enumerate(circuit.data):
        operation = instruction.operation
        if operation.name not in SUPPORTED or getattr(operation,'condition',None) is not None:
            raise ValueError(f'Unsupported operation {operation.name!r}; it was NOT silently discarded')
        qubits = [labels[q] for q in instruction.qubits]
        classical = [labels[c] for c in instruction.clbits]
        wires = qubits + classical
        predecessors = sorted({previous_on_wire[w] for w in wires if w in previous_on_wire})
        # The integer layer is only an earliest-start graph layout with unit-cost
        # operations. It is NOT a calibrated gate duration or a hardware cycle.
        start = max((finish[p] for p in predecessors),default=0)
        duration = 0 if operation.name=='barrier' else 1
        finish[node_id] = start + duration
        critical_parent[node_id] = max(predecessors,key=finish.get) if predecessors else None
        nodes.append(dict(id=node_id,source_operation=node_id,gate=operation.name,
            qubits=qubits,classical_bits=classical,parameters=[str(p) for p in operation.params],
            predecessors=predecessors,unit_start=start,unit_finish=finish[node_id],
            unit_duration=duration,is_t_resource=operation.name in {'t','tdg'}))
        for wire in wires:
            if wire in previous_on_wire:
                pair = (previous_on_wire[wire],node_id)
                edges.setdefault(pair,[]).append(wire)
            previous_on_wire[wire] = node_id

    graph = nx.DiGraph()
    graph.add_nodes_from(range(len(nodes)))
    graph.add_edges_from(edges)
    if not nx.is_directed_acyclic_graph(graph):
        raise RuntimeError('Exported dependency graph is cyclic')
    # Reconstruct from Qiskit's DAG independently. Input/output boundary nodes
    # are omitted from our operation-only export, but all operation edges remain.
    native = circuit_to_dag(circuit)
    native_nodes = list(native.op_nodes())
    if len(native_nodes)!=len(nodes):
        raise RuntimeError('Operation count changed during DAG conversion')
    native_ids = {node._node_id:index for index,node in enumerate(native_nodes)}
    for expected,actual in zip(nodes,native_nodes):
        if expected['gate']!=actual.op.name or expected['qubits']!=[labels[q] for q in actual.qargs] or expected['classical_bits']!=[labels[c] for c in actual.cargs]:
            raise RuntimeError('Native operation insertion order does not match source order')
    native_edges = {(native_ids[p._node_id],native_ids[n._node_id])
        for n in native_nodes for p in native.predecessors(n) if isinstance(p,DAGOpNode)}
    if native_edges!=set(edges):
        raise RuntimeError('Exported dependencies disagree with Qiskit native DAG')
    depth = max(finish.values(),default=0)
    if depth != (circuit.depth() or 0):
        raise RuntimeError('Unit operation depth disagrees with Qiskit circuit depth')
    path = []
    current = max(finish,key=finish.get) if finish else None
    while current is not None:
        path.append(current)
        current = critical_parent[current]
    path.reverse()
    counts = dict(sorted(Counter(n['gate'] for n in nodes).items()))
    active_layers = Counter(n['unit_start'] for n in nodes if n['unit_duration'])
    summary = dict(name=name,qubits=circuit.num_qubits,classical_bits=circuit.num_clbits,
        operations=len(nodes),gates=sum(v for k,v in counts.items() if k not in NON_GATES),
        dependencies=len(edges),unit_operation_depth=depth,
        max_parallel_unit_operations=max(active_layers.values(),default=0),
        t_count=counts.get('t',0),tdg_count=counts.get('tdg',0),
        t_or_tdg_count=counts.get('t',0)+counts.get('tdg',0),
        measurements=counts.get('measure',0),gate_counts=counts,
        acyclic=True,native_dag_agrees=True,
        timing_model='No hardware timing assigned; non-barrier operations have unit cost only for dependency-depth analysis')
    return dict(summary=summary,nodes=nodes,
        edges=[dict(source=a,target=b,wires=w) for (a,b),w in sorted(edges.items())],
        critical_path=path,quantum_wires=[labels[q] for q in circuit.qubits],
        classical_wires=[labels[c] for c in circuit.clbits])


def write_csv(path,rows):
    if not rows:
        path.write_text('',encoding='utf-8')
        return
    with path.open('w',newline='',encoding='utf-8') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()} for row in rows)


def write_preview(data,path,limit=45):
    """A small preview is readable; the full graph remains in JSON/DOT/CSV."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    nodes = data['nodes'][:limit]
    fig,ax = plt.subplots(figsize=(18,6),layout='constrained')
    positions = {}
    for node in nodes:
        wire_index = min((data['quantum_wires'].index(q) for q in node['qubits']),default=0)
        positions[node['id']] = (node['unit_start'],-wire_index)
    for edge in data['edges']:
        if edge['source'] in positions and edge['target'] in positions:
            ax.annotate('',xy=positions[edge['target']],xytext=positions[edge['source']],
                arrowprops=dict(arrowstyle='->',color='#a6b1bd',lw=.8,shrinkA=12,shrinkB=12))
    for node in nodes:
        x,y = positions[node['id']]
        ax.text(x,y,f"{node['id']}\n{node['gate']}",ha='center',va='center',fontsize=7,
                bbox=dict(boxstyle='round,pad=.25',facecolor='#ffdfaa' if node['is_t_resource'] else '#dfecf7',edgecolor='#5b7185'))
    ax.set_yticks(range(-len(data['quantum_wires'])+1,1),list(reversed(data['quantum_wires'])))
    ax.set_xlabel('Earliest unit-operation start layer (not hardware time)')
    ax.set_ylabel('Gate placed at its lowest-numbered operand wire')
    if positions:
        ax.set_xlim(-1,max(x for x,y in positions.values())+1)
    ax.set_ylim(-len(data['quantum_wires'])+.4,.8)
    ax.grid(axis='x',alpha=.15)
    ax.set_title(f"{data['summary']['name']}: first {len(nodes)} of {len(data['nodes'])} operations\nArrows are dependencies; orange = T or T-dagger. Full DAG is exported separately.")
    fig.savefig(path,dpi=150)
    plt.close(fig)


def export_benchmark(source,output,preview=True):
    circuit = qasm2.load(source,strict=True)
    data = build_dag(circuit,source.stem)
    data['source'] = dict(filename=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        parser='Qiskit OpenQASM 2 strict mode',optimization='none',decomposition='none')
    folder = output/source.stem
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'dag.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    write_csv(folder/'nodes.csv',data['nodes'])
    write_csv(folder/'edges.csv',data['edges'])
    with (folder/'dag.dot').open('w',encoding='utf-8') as f:
        f.write('digraph circuit {\n  rankdir=LR;\n')
        for node in data['nodes']:
            label=f"{node['id']}: {node['gate']} {','.join(node['qubits'])}"
            f.write(f"  n{node['id']} [label={json.dumps(label)}];\n")
        for edge in data['edges']:
            f.write(f"  n{edge['source']} -> n{edge['target']} [label={json.dumps(','.join(edge['wires']))}];\n")
        f.write('}\n')
    if preview:
        write_preview(data,folder/'dag_preview.png')
    return data['summary']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files',nargs='+',type=Path,help='Input QASM files (explicit paths)')
    parser.add_argument('--out',type=Path,default=ROOT/'results'/'benchmark_dags')
    parser.add_argument('--no-preview',action='store_true')
    args = parser.parse_args()
    if len({p.stem for p in args.files})!=len(args.files):
        parser.error('Input filenames must have distinct stems to prevent output collisions')
    summaries = []
    for source in args.files:
        summary = export_benchmark(source,args.out,not args.no_preview)
        summaries.append(summary)
        print(f"{source.name}: {summary['operations']} operations, {summary['dependencies']} edges, dependency depth {summary['unit_operation_depth']}",flush=True)
    (args.out/'summary.json').write_text(json.dumps(summaries,indent=2),encoding='utf-8')
    write_csv(args.out/'summary.csv',summaries)
    print(f'Full DAGs and summaries: {args.out.resolve()}')


if __name__=='__main__':
    main()
