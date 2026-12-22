import unittest

from skynet_runtime.source_history import summarize


DAY = 86400
NOW = 10 * DAY + 600


def sample(at, **changes):
    row = dict(status="ok", attempt=at, success=at, signals=[], stats=dict(read=0, fresh=0))
    return dict(row, **changes)


class SourceHistory(unittest.TestCase):
    def test_empty_failure_and_missing_day_are_distinct(self):
        old = sample(NOW - 2*DAY)
        failed = sample(NOW, status="unavailable", success=old["success"], reason="PRIVATE")
        data = {"fl": [failed, old, old], "dev": [sample(NOW)], "contract": [sample(NOW)]}
        report = summarize(data, NOW, days=3)
        self.assertEqual(set(report), {"fl", "dev"})
        self.assertEqual([r["state"] for r in report["fl"]["days"]],
                         ["empty", "unobserved", "unavailable"])
        self.assertEqual(report["fl"]["current"]["state"], "unavailable")
        self.assertEqual(report["dev"]["current"]["state"], "empty")
        self.assertNotIn("PRIVATE", repr(report))

    def test_losses_and_expiry_do_not_become_new_observations(self):
        at = NOW - 800
        stats = dict(read=5, fresh=4, losses={"region": 2, "duplicate": 1})
        row = sample(at, stats=stats, signals=[["PRIVATE", NOW, ["PRIVATE"]]])
        result = summarize({"wl": [row, row]}, NOW, days=2)["wl"]
        before, today = result["days"]
        self.assertEqual(before["state"], "ready")
        self.assertEqual(before["active"], 1)
        self.assertEqual(before["losses"], stats["losses"])
        self.assertEqual(today["state"], "unobserved")
        self.assertEqual(result["current"]["state"], "expired")
        self.assertEqual(result["current"]["expired"], 1)
        self.assertNotIn("PRIVATE", repr(result))
        later = summarize({"wl": [row]}, at + 10800)["wl"]["current"]
        self.assertEqual(later, {"at": at, "state": "outdated"})

    def test_latest_settled_attempt_and_unknown_loss_counts(self):
        data = [sample(NOW, status="running", due=NOW+60), sample(NOW-1, stats=dict(
            read=3, fresh=2, losses={"PRIVATE": 2})), sample(NOW-2, status="format")]
        result = summarize({"fl": data}, NOW)["fl"]
        self.assertEqual(result["days"][-1]["state"], "excluded")
        self.assertEqual(result["days"][-1]["excluded"], 2)
        self.assertIsNone(result["days"][-1]["losses"])
        self.assertEqual(result["current"]["state"], "running")
        self.assertNotIn("PRIVATE", repr(result))

    def test_running_replay_cannot_replace_settled_or_hide_bad_deadline(self):
        for due, state in ((NOW, "outdated"), ("private", "incomplete")):
            row = sample(NOW, status="running", due=due)
            self.assertEqual(summarize({"fl": [row]}, NOW)["fl"]["current"]["state"], state)
            for pair in ([row, sample(NOW)], [sample(NOW), row]):
                self.assertEqual(summarize({"fl": pair}, NOW)["fl"]["current"]["state"], "empty")

    def test_invalid_prior_or_conflicting_readings_do_not_prove_zero(self):
        for rows in ([sample(NOW, success=NOW-1)], [sample(NOW, signals=[None])],
                     [sample(NOW), sample(NOW, status="blocked")]):
            for seq in (rows, rows[::-1]):
                self.assertEqual(summarize({"fl": seq}, NOW)["fl"]["current"]["state"],
                                 "incomplete")
        rows = [sample(NOW+1), sample(NOW-3*DAY), {}]
        result = summarize({"dev": rows}, NOW, days=3)["dev"]
        self.assertEqual(result["current"]["state"], "unobserved")
        self.assertEqual(len(result["days"]), 3)
