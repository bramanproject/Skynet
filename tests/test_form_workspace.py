import os
from pathlib import Path
from tempfile import TemporaryDirectory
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

    def test_replaced_field_stops_before_further_input(self):
        actions=[]
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def call(method,path,data=None):
                if path=="/execute/sync":
                    if data["script"]==forms.STRUCTURE:
                        return [list(row) for row in forms.EXPECTED["release"].items()]
                    return int("scrollY" in data["script"])
                if path=="/url":
                    return (folder/"local.html").as_uri()
                if path.endswith("/property/value"):
                    return "Demo" if actions else ""
                actions.append(path)
            def element(selector):
                return selector+"-new" if actions and selector=="#track" else selector
            with self.assertRaisesRegex(ValueError,"Form changed"):
                forms.run(call,element,folder,"release")
            self.assertEqual(actions,["#artist/value"])

    def test_change_in_filled_form_stops_before_click(self):
        values={}
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def call(method,path,data=None):
                if path=="/execute/sync":
                    if data["script"]==forms.STRUCTURE:
                        return [list(row) for row in forms.EXPECTED["release"].items()]
                    return int("scrollY" in data["script"])
                if path=="/url":
                    return (folder/"local.html").as_uri()
                field=path.split("/")[0]
                if path.endswith("/property/value"):
                    return values.get(field,"")
                if path.endswith("/value"):
                    values[field]=data["text"]
                    if field=="#note":
                        values["#artist"]="Changed"
                    return
                self.fail("Unexpected action")
            with self.assertRaisesRegex(ValueError,"Field changed"):
                forms.run(call,str,folder,"release")
