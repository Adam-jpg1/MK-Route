"""Regression checks for the policy model. No product traffic is generated."""
from math import inf
import unittest

import matrix


class ModelTests(unittest.TestCase):
    def test_parity_waits_for_last_required_arrival(self):
        values = [inf] + [n*20 + 45 for n in range(1,10)]
        matrix.parity(values,180,22)
        self.assertEqual(values[0],225)
        stats = dict(zip(matrix.FIELDS,matrix.metrics(values,0,0,1,0)))
        self.assertEqual(stats["loss_pct"],0)
        self.assertEqual(stats["late_or_lost_80ms_pct"],10)

    def test_two_erasures_or_lost_parity(self):
        values = [inf,inf]+[4]*8
        matrix.parity(values,180,24)
        self.assertEqual(values.count(inf),2)
        values[0] = 13
        matrix.parity(values,180,inf)
        self.assertEqual(values.count(inf),1)

    def test_timing(self):
        self.assertEqual(matrix.timing([1,inf,1]),(120,200))
        self.assertEqual(matrix.timing([1]*12),(60,45))
        self.assertEqual(matrix.timing([1,2,130]),(260,400))
        self.assertEqual(matrix.timing([5000]+[1]*12),(60,45))
        self.assertEqual(matrix.timing([5000]*12),(500,750))

    def test_replaying_healthy_trace_is_deterministic(self):
        trace = matrix.trace("healthy",107)
        a = matrix.simulate("mk_03dbc82",*trace)
        b = matrix.simulate("candidate",*trace)
        self.assertEqual(a,b)
        self.assertEqual(trace,matrix.trace("healthy",107))
        self.assertEqual(a[matrix.FIELDS.index("loss_pct")],0)

    def test_shared_outage(self):
        trace = matrix.trace("all_down",109)
        for policy in matrix.POLICIES:
            data = dict(zip(matrix.FIELDS,matrix.simulate(policy,*trace)))
            self.assertGreater(data["loss_pct"],0)
            self.assertGreaterEqual(data["recovery_ms"],2600)


if __name__=="__main__":
    unittest.main()
