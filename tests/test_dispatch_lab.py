import unittest
from skynet_runtime.dispatch_lab import learn,evaluate
from skynet_runtime import bench


class Search(unittest.TestCase):
    def test_strict_improvement_and_independent_veto(self):
        names=list(range(8))
        graph={k:() for k in names}
        costs={k:100 if k==0 else 1 for k in names}
        best,proof=learn(names,graph,costs,1,names[::-1])
        self.assertTrue(proof["accepted"])
        self.assertEqual(proof["checks"],32)
        self.assertEqual(best[-1],0)
        self.assertEqual(sorted(best),names)
        self.assertEqual(proof["before"],list(bench.simulate(graph,costs,1,"FIFO")))
        costs={k:101 if k==0 else 100 for k in names}
        order,veto=learn(names,graph,costs,1,names[::-1])
        self.assertFalse(veto["accepted"])
        self.assertGreater(veto["checks"],0)
        self.assertEqual(order,names)

    def test_forks_dependencies_and_forged_jobs(self):
        graph={0:(),1:(),2:(1,),3:(0,2)}
        costs={0:5,1:4,2:7,3:1}
        self.assertEqual(evaluate([0,1],graph,costs,2),bench.simulate(graph,costs,2,"FIFO"))
        for bad in ([1,1],[0,2],[0,1,2],[]):
            with self.assertRaises(ValueError):
                learn([0,1],graph,costs,1,bad)
        self.assertEqual(learn([0,1],graph,costs,2,[1,0]),([0,1],{}))

class DailyDiscovery(unittest.TestCase):
    def test_repeatable_fresh_tasks_and_counterexamples(self):
        from skynet_runtime import frontier
        result=frontier.markers(739972)
        self.assertEqual(result,frontier.markers(739972))
        self.assertEqual(result["cases"],128)
        self.assertEqual(result["loss"]+result["alarms"],0)
        self.assertGreater(result["unknown"],0)
        self.assertEqual(result["unknown"],result["resolved"])
        self.assertNotEqual(result,frontier.markers(739973))
        score=frontier.batches(739972)
        self.assertEqual(score["cases"],24)
        self.assertEqual(score["regressed"],0)
        self.assertGreater(score["adopted"],0)
        self.assertLess(score["adopted"],score["cases"])

    def test_study_veto_and_no_stale_guidance(self):
        import test_portfolio
        from unittest.mock import patch
        from skynet_runtime import frontier, portfolio, autonomy as a, bench, council
        from datetime import timedelta
        test_portfolio.Portfolio.setUp(self)
        self.task["local_checks"]=["dispatch","cadence"]
        a.save(self.db,council.key(bench.QUEUE),phase="complete",decision="tested",result={"method":"forecast"})
        record=dict(seed=739971,topic="regression",regressed=1,example=0,cases=24)
        with patch.object(frontier,"batches",return_value=record):
            state=test_portfolio.Portfolio.cycle(self)
        self.assertFalse(portfolio.use_forecast(self.db,self.sha,self.plan))
        def hints(sha,latest):
            return frontier.guidance(self.db,sha,self.plan,latest)
        self.assertEqual(hints(self.sha,state)[0]["topic"],"regression")
        self.assertEqual(hints(self.sha,{}),[])
        self.assertEqual(hints("f"*40,state),[])
        self.now+=timedelta(days=1)
        self.assertEqual(hints(self.sha,state),[])
