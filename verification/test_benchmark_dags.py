"""Check dependencies, parallelism, resource ordering and the supplied benchmarks."""
from pathlib import Path
import unittest
from qiskit import QuantumCircuit, qasm2
from parse_benchmarks import build_dag


class BenchmarkDagTests(unittest.TestCase):
    def test_independent_gates_are_parallel(self):
        circuit=QuantumCircuit(2)
        circuit.h(0);circuit.x(1);circuit.cx(0,1);circuit.t(0)
        dag=build_dag(circuit)
        self.assertEqual(dag['nodes'][0]['predecessors'],[])
        self.assertEqual(dag['nodes'][1]['predecessors'],[])
        self.assertEqual(dag['nodes'][2]['predecessors'],[0,1])
        self.assertEqual(dag['nodes'][3]['predecessors'],[2])
        self.assertEqual(dag['summary']['unit_operation_depth'],3)

    def test_measurements_keep_classical_write_dependencies(self):
        circuit=QuantumCircuit(2,1)
        circuit.measure(0,0);circuit.measure(1,0)
        dag=build_dag(circuit)
        self.assertEqual(dag['nodes'][1]['predecessors'],[0])
        self.assertIn('c[0]',dag['edges'][0]['wires'])

    def test_barriers_are_fences_with_zero_unit_duration(self):
        circuit=QuantumCircuit(2)
        circuit.h(0);circuit.barrier();circuit.x(1)
        dag=build_dag(circuit)
        self.assertEqual(dag['nodes'][1]['unit_duration'],0)
        self.assertEqual(dag['nodes'][2]['predecessors'],[1])
        self.assertEqual(dag['summary']['unit_operation_depth'],2)

    def test_unsupported_rotation_is_not_silently_ignored(self):
        circuit=QuantumCircuit(1);circuit.rz(.2,0)
        with self.assertRaises(ValueError):build_dag(circuit)

    def test_t_and_tdagger_are_both_preserved(self):
        circuit=QuantumCircuit(1);circuit.t(0);circuit.tdg(0)
        dag=build_dag(circuit)
        self.assertEqual([n['gate'] for n in dag['nodes']],['t','tdg'])
        self.assertEqual(dag['summary']['t_or_tdg_count'],2)

    def test_supplied_benchmarks_match_independent_expected_counts(self):
        folder=Path(__file__).resolve().parent.parent/'benchmarks'
        expected={'adder_n10_ft':(10,142,99,56),'ising_n10_ft':(10,52834,7624,20728),
                  'shor_n5_ft':(5,65,51,23)}
        for name,values in expected.items():
            data=build_dag(qasm2.load(folder/(name+'.qasm'),strict=True))
            s=data['summary']
            self.assertEqual((s['qubits'],s['operations'],s['unit_operation_depth'],s['t_or_tdg_count']),values)
            self.assertTrue(s['native_dag_agrees'])
            self.assertTrue(all(e['source']<e['target'] for e in data['edges']))


if __name__=='__main__':unittest.main()
