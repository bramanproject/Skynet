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


class ChangingCapacity(unittest.TestCase):
    def test_returning_worker_starts_work_between_completions(self):
        graph = {0: (), 1: (), 2: (1,)}
        done = dispatch_lab.completion_times(
            [0, 1], graph, {0: 10, 1: 2, 2: 3}, 1, ((2, 2),))
        self.assertEqual(done, {0: 10, 1: 4, 2: 7})

    def test_shrink_is_nonpreemptive_and_applies_before_new_starts(self):
        graph = {i: () for i in range(4)}
        costs = dict(enumerate((3, 10, 2, 1)))
        done = dispatch_lab.completion_times(
            list(graph), graph, costs, 2, ((3, 1), (6, 2)))
        self.assertEqual(done, {0: 3, 1: 10, 2: 8, 3: 9})
        self.assertEqual(dispatch_lab.evaluate(list(graph), graph, costs, 2), (10, 24))

    def test_invalid_changes_are_rejected(self):
        for changes in (((2, 0),), ((2, 3), (2, 1)), ((3, 1), (2, 2)), ((1, True),)):
            with self.assertRaises(ValueError):
                dispatch_lab.completion_times([0], {0: ()}, {0: 5}, 1, changes)

    def test_static_winner_can_delay_a_chain_when_capacity_changes(self):
        names = list(range(9))
        graph = {k: () for k in names}
        graph.update({9: (8,), 10: (9,), 11: (10, 8)})
        costs = dict(enumerate((60, 7, 1, 60, 1, 7, 1, 1, 2, 30, 60, 1)))
        candidate = [2, 4, 6, 7, 8, 1, 5, 0, 3]
        fifo, proposed = (dispatch_lab.evaluate(w, graph, costs, 1)
                          for w in (names, candidate))
        self.assertEqual(fifo[0], proposed[0])
        self.assertLess(proposed[1], fifo[1])
        self.assertEqual(frontier.capacity_trial(names, graph, costs, 1, 8), (123, 507, 30))
        self.assertEqual(frontier.capacity_trial(candidate, graph, costs, 1, 8), (130, 460, 37))
        actual = {k: 100*v for k, v in costs.items()}
        result = frontier._capacity_replay(names, candidate, graph, costs, actual, 1, 8)
        self.assertEqual((result["unguarded"], result["vetoes"], result["regressed"]), (1, 1, 0))
        self.assertEqual(result["selected_wait"], 3000)
        self.assertEqual(result["proposed_wait"], 3700)

    def test_daily_study_retains_useful_candidates(self):
        study = frontier.batches(739972)
        changing = study["changing"]
        self.assertEqual(changing["cases"], 24)
        self.assertGreater(changing["unguarded"], changing["regressed"])
        self.assertLess(changing["vetoes"], study["adopted"])
        self.assertLess(changing["selected_wait"], changing["fifo_wait"])
        self.assertEqual(changing["decision"], "guarded")

    def test_blind_regression_is_kept_as_evidence_and_selects_fifo(self):
        study = frontier.batches(740037)
        changing = study["changing"]
        self.assertGreater(changing["regressed"], 0)
        self.assertEqual(changing["decision"], "FIFO")
        self.assertEqual(study["topic"], "regression")
        self.assertEqual(study["example"], changing["example"])
        self.assertEqual(changing["retained_wait"], changing["fifo_wait"])
