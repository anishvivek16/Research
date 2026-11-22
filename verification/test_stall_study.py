"""Small hand-calculated circuits check the scheduling assumptions."""
import unittest
import numpy as np
from stall_study import schedule, latency_pool


def node(i, parents=(), cost=1):
    return dict(id=i, predecessors=list(parents), unit_duration=cost)


class StallStudyTests(unittest.TestCase):
    def test_fraction_carries_instead_of_rounding_each_gate(self):
        a,b,exact = schedule([node(0),node(1,[0]),node(2,[1])], [[.4],[.4],[.4]])
        self.assertEqual((a,int(b[0])), (3,4))
        self.assertAlmostEqual(exact[0],4.2)

    def test_exact_boundary_and_more_than_one_stall(self):
        a,b,_ = schedule([node(0),node(1,[0])], [[.4,2.7],[.6,.4]])
        np.testing.assert_array_equal(b,[3,5])
        self.assertEqual(a,2)

    def test_zero_delay_preserves_dag_depth(self):
        nodes=[node(0),node(1),node(2,[0,1])]
        a,b,_=schedule(nodes,np.zeros((3,2)))
        self.assertEqual(a,2)
        np.testing.assert_array_equal(b,[2,2])

    def test_parallel_delays_are_not_globally_summed(self):
        nodes=[node(0),node(1),node(2,[0,1])]
        a,b,_=schedule(nodes,[[.8],[.8],[.3]])
        self.assertEqual((a,int(b[0])),(2,3))
        a,b,_=schedule(nodes,[[.8],[.8],[.3]],'serial')
        self.assertEqual((a,int(b[0])),(3,4))

    def test_delay_can_change_the_critical_branch(self):
        nodes=[node(0),node(1,[0]),node(2),node(3,[1,2])]
        a,b,exact=schedule(nodes,[[0],[0],[3],[0]])
        self.assertEqual((a,int(b[0])),(3,5))

    def test_barrier_is_free_and_keeps_dependencies(self):
        nodes=[node(0),node(1,[0],0),node(2,[1])]
        self.assertEqual(schedule(nodes,[[.6],[0],[.4]])[1][0],3)
        with self.assertRaises(ValueError):
            schedule(nodes,[[0],[1],[0]])

    def test_invalid_latencies_or_topology_fail(self):
        for value in [-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):
                schedule([node(0)],[[value]])
        with self.assertRaises(ValueError):
            schedule([node(0,[1])],[[0]])

    def test_cannot_relabel_another_distance(self):
        rows=[dict(decoder='mwpm',distance=5,rounds=5,noise=.001,
                   geometry_key='surface-z_d5_r5_p0.001',decode_us=10)]
        with self.assertRaises(ValueError):
            latency_pool(rows,'mwpm',15,15,.001,'surface-z')
        np.testing.assert_array_equal(latency_pool(rows,'mwpm',5,5,.001,'surface-z')[0],[10])


if __name__ == '__main__':
    unittest.main()
