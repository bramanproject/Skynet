import unittest
from skynet_runtime import bench,dispatch_lab,frontier


class VariableCapacity(unittest.TestCase):
    def test_deadline_can_slip_despite_average_improvement(self):
        names=list(range(11))
        graph={k:() for k in names}
        graph.update({11:(6,),12:(11,),13:(12,10)})
        estimates=dict(enumerate((7,60,2,30,60,1,30,30,2,60,60,60,60,60)))
        actual=dict(enumerate((813,3100,142,4097,5795,114,2634,4363,257,7426,4950,3824,5598,8137)))
        hint=bench.order(names,graph,estimates,bench.forecast(graph,estimates,6))
        choice,proof=dispatch_lab.learn(names,graph,estimates,6,hint)
        unsafe=[5,2,8,0,3,6,7,1,4,9,10]
        self.assertEqual(dispatch_lab.evaluate(unsafe,graph,actual,6),(20801,78182))
        self.assertEqual(dispatch_lab.evaluate(names,graph,actual,6),(20659,78683))
        self.assertEqual(proof["checks"],32)
        self.assertGreater(proof["stress"],0)
        self.assertEqual(choice,names)
        self.assertFalse(proof["accepted"])

    def test_independent_daily_samples_cover_every_pool_size(self):
        for day in (739972,739973):
            report=frontier.batches(day)
            self.assertEqual(report["capacity"],[4]*6)
            self.assertEqual(sum(report["capacity"]),report["cases"])
            self.assertLessEqual(report["adopted"]+report["vetoes"],report["cases"])
            self.assertEqual(report,frontier.batches(day))
            self.assertEqual(report["regressed"],0)

    def test_new_stress_checks_still_admit_clear_improvements(self):
        names=list(range(7))
        graph={x:() for x in names}
        costs={x:100 if x==0 else 1 for x in graph}
        best,proof=dispatch_lab.learn(names,graph,costs,1,names[::-1])
        self.assertGreaterEqual(proof["stress"],64)
        self.assertTrue(proof["accepted"])
        self.assertEqual(best[-1],0)
        self.assertEqual(sorted(best),names)
