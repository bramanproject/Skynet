import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import resume_audit
from skynet_runtime import agent, audit, audit_resume, mission, office, owner_plan


class StageTwo(unittest.TestCase):
    def setUp(self):
        self.plan = owner_plan.checked(json.loads(
            (audit_resume.ROOT / "skynet_runtime/owner_agenda.json").read_text()))

    def test_same_criteria_in_guide_and_brief(self):
        checks = audit.stage_checks()
        self.assertEqual(set(checks), set(range(1, 101)))
        self.assertEqual(len(set(checks.values())), 100)
        report = resume_audit.render()
        for n, criterion in checks.items():
            row, = [s for s in report.splitlines() if s.startswith(f"| {n} | ")]
            self.assertIn(criterion, row)
            self.assertIn(audit.STEPS[n], row)
        evidence = {n: True for n, record in audit.RECORDS.items() if record["state"] == "bench"}
        brief = audit.next_brief(self.plan, {}, {}, evidence)
        self.assertEqual(brief["number"], 55)
        self.assertIn(checks[55], brief["check"])
        self.assertIn("ЭТАП 2", agent.SYSTEM_PROMPT)
        self.assertIn("ЭТАП 2", " ".join(mission.plan_facts(self.plan)))

    def test_office_shows_checks_without_offering_unverified_work(self):
        data = dict(at="2026-12-24T00:00:00+00:00", sha="a"*40, workers=1, capacity=1,
                    queued=0, active=[], paused=False, development=True,
                    cycle=dict(brief=dict(goal="Example", check="Review", number=48)))
        page = office.render(data, self.plan).decode()
        self.assertEqual(page.count("<br>Проверка · "), 100)
        self.assertIn(audit.stage_checks()[48], page)
        with patch.object(audit, "stage_checks", side_effect=ValueError):
            page = office.render(data, self.plan).decode()
            self.assertNotIn("ПРЕДЛОЖЕНИЕ ДИРЕКТОРА", page)
            self.assertIn("Нужна сверка", page)

    def test_changed_criteria_cannot_silently_drive_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "audits").mkdir()
            (root / "audits/stage-2.json").write_text("{}")
            with self.assertRaises(ValueError):
                audit.stage_checks(root)
        with patch.object(audit, "stage_checks", side_effect=ValueError):
            self.assertEqual(audit.next_brief(self.plan, {}, {}), {})
            with self.assertRaises(ValueError):
                resume_audit.render()
