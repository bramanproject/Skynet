import unittest
from unittest.mock import patch

from pilots import development_cycle as cycle
from pilots.recovery_checks import cases


class Recovery(unittest.TestCase):
    def setUp(self):
        items = [dict(key=cycle.digest(n), step=n, goal="local", check="test") for n in (46,47)]
        self.enterContext(patch.object(cycle, "goals", return_value=items))
        self.args = dict(now=10, head="1"*40, base="2"*40, main="3"*40, paused=False,
                         policy=dict(sha="3"*40, mode="local", at=10), state="new")
        for event in (None, "designed", "built", None):
            args = self.args
            msg = dict(kind=event, token=args["state"]["active"]["token"],
                       proof=cycle.digest(event)) if event else None
            if event=="built":
                msg["parent"]=args["head"]
                args["head"]="4"*40
                args["ci"]=dict(sha=args["head"],run=71,status="success")
            args["state"]=cycle.advance(**args,event=msg)["state"]
        self.assertEqual(args["state"]["active"]["phase"],"review")
        self.token=args["state"]["active"]["token"]
        self.vote=dict(kind="verified",token=self.token,proof=cycle.digest("vote"),
                       independent=True,reproduced=True,handoff=True)
        self.closed=cycle.advance(**args,event=self.vote)["state"]

    def test_generated_recovery_contract(self):
        generated=list(cases(cycle.LEASE))
        self.assertEqual(len(set(generated)),216)
        ci=self.args["ci"]
        inputs=dict(same=ci,absent=None,pending=dict(ci,status="queued"),
                    failed=dict(ci,status="failure"),other_run=dict(ci,run=72),
                    other_head=dict(ci,sha="5"*40))
        for case in generated:
            with self.subTest(case=case):
                saved=self.closed if case.signal=="duplicate" else self.args["state"]
                state=cycle.checkpoint(cycle.marker(saved))
                now=10+case.elapsed
                msg=(dict(kind="resume",token=self.token,proof=cycle.digest("no effect"))
                     if case.signal=="resume" else self.vote)
                args=dict(self.args,state=state,now=now,paused=case.paused,busy=case.busy,
                          ci=inputs[case.ci],policy=dict(self.args["policy"],at=now))
                if case.expected=="reject":
                    with self.assertRaises(ValueError):
                        cycle.advance(**args,event=msg)
                else:
                    result=cycle.advance(**args,event=msg)
                    self.assertEqual(result["action"],case.expected)
                    if case.expected=="review":
                        self.assertNotEqual(result["token"],self.token)
                        self.assertEqual(result["state"]["active"]["run"],71)
                        with self.assertRaises(ValueError):
                            cycle.advance(**dict(args,state=result["state"]),event=self.vote)
                    elif case.expected=="ready":
                        self.assertIsNone(result["state"]["active"])
                        self.assertEqual(result["state"]["closed"],self.closed["closed"])
                    else:
                        self.assertEqual(result["state"],saved)
                self.assertEqual(state,saved)

    def test_stale_failure_cannot_restart_implementation(self):
        failure=dict(kind="failed",token=self.token,proof=cycle.digest("failure"),cause="regression")
        for ci in (None,dict(self.args["ci"],run=72),dict(self.args["ci"],status="failure")):
            with self.assertRaises(ValueError):
                cycle.advance(**dict(self.args,ci=ci),event=failure)
        result=cycle.advance(**self.args,event=failure)
        self.assertEqual(result["state"]["active"]["attempt"],2)
