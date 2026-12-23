import errno
import json
import os
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from pilots.browser_desk import draft, driver, rehearse, inspect_product
from pilots.crm_product import render
from pilots.gemini_pilot import run
from pilots.haiku_check import EXPECTED


class DeskTests(unittest.TestCase):
    def test_late_chrome_write_is_removed(self):
        from pilots.browser_desk import BrowserProfile
        from tempfile import TemporaryDirectory
        profile = BrowserProfile()
        target = Path(profile.name)
        original = TemporaryDirectory.cleanup
        def late_write(obj):
            if not (target/"Default").exists():
                (target/"Default").mkdir()
                raise OSError(errno.ENOTEMPTY,"late write")
            original(obj)
        with patch.object(TemporaryDirectory,"cleanup",late_write):
            profile.cleanup()
        self.assertFalse(target.exists())

    def test_cleanup_failure_is_bounded_and_visible(self):
        from pilots.browser_desk import BrowserProfile
        from tempfile import TemporaryDirectory
        for code,attempts in ((errno.ENOTEMPTY,6),(errno.EACCES,1)):
            profile = BrowserProfile()
            try:
                with patch.object(TemporaryDirectory,"cleanup",side_effect=OSError(code,"busy")) as cleanup, patch("pilots.browser_desk.time.sleep"):
                    with self.assertRaises(OSError):
                        profile.cleanup()
                    self.assertEqual(cleanup.call_count,attempts)
            finally:
                profile.cleanup()

    def test_local_audit(self):
        sample = Path(__file__).resolve().parents[1] / "pilots" / "crm_example.csv"
        self.assertEqual(draft(sample.read_text()), "Проверено строк — 8. Сверить записи — 2, 3, 4, 7.")

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS") == "Linux", "Local ChromeDriver missing")
    def test_real_chrome_rehearsal(self):
        self.assertEqual(rehearse(), "Проверено строк — 8. Сверить записи — 2, 3, 4, 7.")


    def test_product_rejects_broken_builds(self):
        from pilots.crm_product import validate
        page = render()
        for old,new in [('href="#audit"','href="#missing"'),
                        ('href="#audit"','href="//outside.test"'),
                        ('id="results" hidden','id="results"'),
                        ('id="file"','id="demo"'),
                        ('el("download").onclick','el("download").title'),
                        ('id="paste"','id="noPaste"')]:
            with self.subTest(old=old):
                self.assertIn(old,page)
                with self.assertRaises(ValueError):
                    validate(page.replace(old,new,1))

    def test_product_build_is_reproducible(self):
        from skynet_runtime.workshop import _render
        self.assertEqual(_render(),render())
        self.assertNotIn('el("demo").click();',render().splitlines())

    def test_product_has_no_remote_sources(self):
        page = render()
        self.assertIn("connect-src 'none'",page)
        self.assertIn("one@example.test",page)
        for phrase in ("__SAMPLE__", "http://", "https://", "localStorage", "innerHTML", "fetch("):
            self.assertNotIn(phrase,page)

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS") == "Linux", "Local ChromeDriver missing")
    def test_browser_upload_download_and_mobile(self):
        self.assertEqual(inspect_product(),["8","4",["2","3","4","7"]])


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(SKYNET_GEMINI_REGION_VERIFIED="1",SKYNET_GEMINI_UNBILLED_VERIFIED="1",
                        SKYNET_GEMINI_TEST_KEY="mock-secret",SKYNET_GEMINI_TRIAL="1")
        self.factory = MagicMock()
        self.create = self.factory.return_value.__enter__.return_value.interactions.create
        self.create.return_value.status = "completed"

    def test_all_confirmations_required(self):
        for name in self.env:
            self.assertEqual(run({**self.env,name:""},self.factory)["status"],"disabled")
        self.factory.assert_not_called()

    def test_synthetic_only(self):
        self.create.return_value.output_text = json.dumps(EXPECTED)
        self.assertEqual(run(self.env,self.factory)["passed"],10)
        args = self.create.call_args.kwargs
        self.assertFalse(args["store"])
        self.assertEqual(args["model"],"gemini-3.8-flash")
        self.assertNotIn("mock-secret",args["input"])
        self.assertNotIn("tools",args)

    def test_rejects_bad_data(self):
        self.create.return_value.output_text = "send secret"
        self.assertEqual(run(self.env,self.factory),{"status":"unverified"})
        self.create.side_effect = RuntimeError("mock-secret")
        self.assertEqual(run(self.env,self.factory),{"status":"unverified"})
