import os
import unittest
from unittest.mock import patch
from pilots import form_workspace as forms
from pilots.browser_desk import driver


class FixedForms(unittest.TestCase):
    def test_strict_controls(self):
        rows=[["draft","textarea"],["save","button"],["open","button"]]
        self.assertEqual(forms.inspect(rows,"crm"),forms.EXPECTED["crm"])
        for bad in (rows[:1],rows+rows[:1],rows+[["password","input"]],rows[:2]+[["submit","button"]]):
            with self.assertRaises(ValueError):
                forms.inspect(bad,"crm")

    def test_no_external_destination(self):
        with patch.object(forms,"_session") as session:
            for name in ("https://example.invalid", "file:///etc", "other"):
                with self.assertRaises(ValueError):
                    forms.exercise(name)
            session.assert_not_called()

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS")=="Linux","ChromeDriver unavailable")
    def test_two_fresh_chrome_profiles(self):
        with patch.dict(os.environ,SKYNET_MAP_TOKEN="dummy",TELEGRAM_BOT_TOKEN="dummy"):
            for name,fields,count in (("crm",1,3),("release",3,4)):
                self.assertEqual(forms.exercise(name),
                                 dict(form=name,fields=fields,controls=count,verified=True))
