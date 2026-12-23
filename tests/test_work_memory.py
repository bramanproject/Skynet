from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from pilots.work_memory import project_view
from skynet_runtime import export_check, mission


VERSION = "2026-12-22.6"
REVISION = "a" * 40
WORK = "audit-work:v1:7"
MEMORY = "project-memory:v1:7:skynet"


def view(snapshot, owner=7, project="skynet"):
    return project_view(snapshot, owner, project, version=VERSION, revision=REVISION)


def note(number, kind):
    return dict(id=number, kind=kind, source="owner-telegram",
                created="2026-10-01T10:00:00+00:00", text="private placeholder")


def receipt():
    stamp = mission.plan_version([VERSION, REVISION, "exports", []]).hex()
    return dict(stamp=stamp, state="done", output=export_check.verify())


class WorkMemory(unittest.TestCase):
    def test_project_notes_and_reproducible_work_are_separate_after_reload(self):
        rows = [note(i, kind) for i, kind in enumerate(
            ("гипотеза", "факт", "решение", "результат", "результат"), 1)]
        data = {MEMORY: rows, WORK: {"exports": receipt(), "book": {"output": "hidden"}}}
        before = deepcopy(data)
        with patch("socket.socket", side_effect=AssertionError):
            result = view(json.loads(json.dumps(data)))
        self.assertEqual(result["notes"], {"факт": (2,), "гипотеза": (1,),
                                           "решение": (3,), "результат": (5, 4)})
        self.assertEqual(result["exports"], {"state": "reproduced", "holdout_groups": 4})
        self.assertEqual(data, before)
        for value in ("private", "hidden", "placeholder", REVISION, data[WORK]["exports"]["stamp"]):
            self.assertNotIn(value, str(result))

    def test_no_transfer_between_owners_or_projects(self):
        data = {MEMORY: [note(7, "решение")], WORK: {"exports": receipt()},
                "project-memory:v1:7:медиа": [note(9, "факт")]}
        self.assertEqual(view(data, 7, "медиа")["notes"], {"факт": (9,)})
        self.assertIsNone(view(data, 7, "медиа")["exports"])
        self.assertEqual(view(data, 8), {"notes": {}, "exports": {"state": "missing"}})
        for owner, project in ((True, "skynet"), (0, "skynet"), (7, "skynet:other")):
            with self.assertRaises(ValueError):
                view(data, owner, project)

    def test_a_result_note_cannot_stand_in_for_work(self):
        data = {MEMORY: [dict(note(1, "результат"), **receipt())]}
        self.assertEqual(view(data)["exports"]["state"], "missing")
        data[WORK] = {"exports": receipt()}
        with patch.object(export_check, "verify", side_effect=AssertionError):
            for version, revision in ((VERSION, "b" * 40), ("2026-12-22.5", REVISION)):
                result = project_view(data, 7, "skynet", version=version, revision=revision)
                self.assertEqual(result["exports"]["state"], "stale")
            data[WORK]["exports"]["state"] = "blocked"
            self.assertEqual(view(data)["exports"], {"state": "blocked"})

    def test_reject_altered_or_incomplete_evidence(self):
        for changed in (dict(holdout_groups=3), dict(repaired=1), dict(refused=False),
                        dict(extra="private"), dict(holdout_groups=4.0)):
            proof = receipt()
            proof["output"].update(changed)
            self.assertEqual(view({WORK: {"exports": proof}})["exports"], {"state": "mismatch"})
        data = {WORK: {"exports": receipt()}, MEMORY: [note(7, "решение")]}
        with patch.object(export_check, "verify", side_effect=ValueError("private")):
            self.assertEqual(view(data), {"notes": {"решение": (7,)},
                                          "exports": {"state": "mismatch"}})

    def test_ambiguous_notes_never_become_references(self):
        for rows in ([note(4, "факт"), note(4, "результат")], [note(1, "unknown")],
                     [dict(note(1, "факт"), source="other")], [note(True, "решение")],
                     [note(i, "факт") for i in range(1, 12)]):
            with self.assertRaises(ValueError):
                view({MEMORY: rows})

    def test_receipt_from_real_local_cycle_after_database_reopen(self):
        from test_audit_work import Production
        from skynet_runtime import audit, audit_work, project_memory
        from skynet_runtime.store import Store

        # Use the same temporary database and fixed clock as the cycle tests.
        fixture = Production()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with patch("socket.socket", side_effect=AssertionError):
            project_memory.handle(fixture.db, 1, "skynet результат Пробная сверка", 41)
            fixture.run_work()
            path = fixture.db.path
            fixture.db.close()
            reopened = Store(path)
            self.addCleanup(reopened.close)
            data = {project_memory.key(1, "skynet"): project_memory.records(reopened, 1, "skynet"),
                    audit_work.KEY + "1": audit_work._load(reopened, audit_work.KEY + "1")}
            result = project_view(data, 1, "skynet", version=audit.PLAN["version"],
                                  revision=fixture.sha)
            self.assertEqual(result["notes"], {"результат": (41,)})
            self.assertEqual(result["exports"], {"state": "reproduced", "holdout_groups": 4})
