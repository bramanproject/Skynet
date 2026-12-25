import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from skynet_runtime import audit, audit_resume, mission, owner_plan
import resume_audit


class Continuity(TestCase):
    def setUp(self):
        self.plan=owner_plan.checked(json.loads(Path(audit.__file__).with_name("owner_agenda.json").read_text()))

    def test_all_steps_and_generated_handoff(self):
        self.assertFalse(audit.CHANGED)
        self.assertEqual(len(audit.TRACKS),5)
        self.assertEqual(set(audit.RECORDS),set(range(1,101)))
        self.assertEqual(resume_audit.render(),(audit_resume.ROOT/"AUDIT_PROGRESS.md").read_text())
        rows=audit.queue_view(self.plan,{},{})
        self.assertEqual({r["number"] for r in rows if "number" in r},set(audit.STEPS))
        self.assertIn("этапы разработки"," ".join(mission.plan_facts(self.plan)))
        self.assertNotIn("этапы разработки"," ".join(mission.plan_facts(owner_plan._Plan(self.plan,"",True))))

    def test_reopen_only_changed_scope(self):
        def read(p):
            return b"changed" if p.name=="model_turn.py" else saved(p)
        saved=Path.read_bytes
        with patch.object(Path,"read_bytes",read):
            state,_,changed=audit_resume.read(audit.PLAN)
        self.assertEqual(changed,["skynet_runtime/model_turn.py"])
        self.assertEqual(state[16]["state"],"stale")
        self.assertEqual(state[21]["state"],"bench")
        with patch.object(audit,"RECORDS",state):
            evidence=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
            self.assertEqual(audit.next_brief(self.plan,{},{},evidence)["number"],16)

    def test_new_audit_cannot_inherit_unverified_receipts(self):
        self.assertFalse(audit_resume.load(dict(audit.PLAN,version="future"))[0])
        self.assertFalse(audit_resume.load(dict(audit.PLAN,source=dict(audit.PLAN["source"],approved=False)))[0])

    def test_missing_checkpoint_does_not_restart_the_sprint(self):
        with patch.object(audit, "RECORDS", {}):
            self.assertFalse(audit.next_brief(self.plan,{},{},audit.EVIDENCE))

    def test_prerequisites_before_generation(self):
        evidence=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
        self.assertEqual(audit.next_brief(self.plan,{},{},evidence)["number"],55)
        with patch.dict(audit.RECORDS,{48:{"state":"stale"}}):
            earlier=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
            self.assertNotIn(49,earlier)
            self.assertEqual(audit.next_brief(self.plan,{},{},earlier)["number"],48)
        with patch.dict(audit.RECORDS,{44:{"state":"stale"}}):
            later=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
            self.assertEqual(audit.next_brief(self.plan,{},{},later)["number"],44)
            self.assertNotIn(47,later)
            self.assertIn(25,later)
        with patch.dict(audit.RECORDS,{15:{"state":"stale"}}):
            later=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
            self.assertEqual(audit.next_brief(self.plan,{},{},later)["number"],15)
            self.assertEqual(audit.next_brief(self.plan,{},{},later,blocked=[15])["number"],55)
        for step in (26,64,65):
            with patch.dict(audit.RECORDS,{step:{"state":"stale"}}):
                later=audit.local_evidence(dict(remaining=0,unique=1,blocked=[],held=0))
                self.assertEqual(audit.next_brief(self.plan,{},{},later)["number"],step)
                if step==64:
                    self.assertNotIn(65,later)
                if step==26:
                    self.assertIn(65,later)
        for n in (41,42,43,45,46):
            partial=dict(evidence)
            del partial[n]
            self.assertEqual(audit.next_brief(self.plan,{},{},partial)["number"],n)
