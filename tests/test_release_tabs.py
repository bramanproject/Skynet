"""Cross-page tests for isolated release editing. Synthetic data only."""
import os
import unittest
from unittest.mock import patch
from pilots import browser_desk, release_tabs
from test_release_form import snapshot


class ReleaseTabs(unittest.TestCase):
    def test_each_action_once_or_stop_on_lost_progress(self):
        for duet in (False, True):
            for fault in ("", "lost", "duplicate", "sent", "required", "stale", "missing_preview"):
                with self.subTest(duet=duet, fault=fault):
                    row = snapshot()
                    calls = []
                    def apply(key, value):
                        self.assertNotIn(key, calls)
                        calls.append(key)
                        if key == "duet":
                            row.update(duet=True, required=True, enabled=True)
                        elif key == "preview":
                            row.update(readback="Demo/" + row["guest"], previews=1)
                            if fault == "lost":
                                row["track"] = ""
                            if fault == "duplicate":
                                row["previews"] = 2
                            if fault == "sent":
                                row["sent"] = True
                            if fault == "required":
                                row["required"] = not duet
                            if fault == "missing_preview":
                                row.update(readback="", previews=0)
                        elif fault != "stale":
                            row[key] = value
                    if fault:
                        with self.assertRaises(ValueError):
                            release_tabs.fill(lambda:row.copy(),apply,duet)
                    else:
                        self.assertTrue(release_tabs.fill(lambda:row.copy(),apply,duet))
                        self.assertEqual(calls, ["track"]+(["duet","guest"] if duet else [])+["preview"])

    @unittest.skipUnless(browser_desk.driver() or os.getenv("RUNNER_OS")=="Linux", "ChromeDriver unavailable")
    def test_two_pages_return_and_mutation(self):
        def fixture(call, element, folder):
            for duet in (False, True):
                self.assertTrue(release_tabs.run(call,element,folder,duet))
            altered = release_tabs.FORM.replace("window.open(", "track.value='';window.open(")
            with patch.object(release_tabs, "FORM", altered), self.assertRaises(ValueError):
                release_tabs.run(call,element,folder,True)
            return True
        with patch.object(browser_desk,"_test_product",fixture):
            self.assertTrue(browser_desk.inspect_product())
