"""Audit 26. Local preview only, no submit or external targets."""
import os
import unittest
from unittest.mock import patch

from pilots import browser_desk as desk
from pilots.release_form import advance


PAGE = """<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<form id="release" onsubmit="event.preventDefault();document.body.dataset.sent='yes'">
<input id="track" required>
<input id="duet" type="checkbox" onchange="
 const guest=document.getElementById('guest');
 guest.disabled=!this.checked; guest.required=this.checked">
<input id="guest" disabled>
<button type="button" id="preview" onclick="
 if(this.form.checkValidity()){
 this.form.hidden=true;
 const card=document.getElementById('card'); card.hidden=false;
 document.querySelector('output').textContent=['track','guest'].map(
 k=>document.getElementById(k).value).join('/');
 this.dataset.count=String(Number(this.dataset.count||0)+1)
 }">Review</button></form>
<div id="card" hidden><output></output>
<button type="button" id="back" onclick="
 document.getElementById('card').hidden=true;
 document.getElementById('release').hidden=false">Back</button></div>"""


def snapshot(**changes):
    fields = dict(track="", duet=False, enabled=False, required=False, guest="",
                  screen="edit", previews=0, sent=False, readback="")
    fields.update(changes)
    return fields


class ReleaseForm(unittest.TestCase):
    def test_dependency_changes_before_guest_input(self):
        state = snapshot(track="Demo")
        self.assertEqual(advance(state, True), ("duet", None))
        state.update(duet=True, enabled=True, required=True)
        self.assertEqual(advance(state, True), ("guest", "Guest"))
        state["guest"] = "Guest"
        self.assertEqual(advance(state, True), ("preview", None))
        self.assertEqual(advance(snapshot(track="Demo"), False), ("preview", None))

    def test_refuse_overwrite_changed_controls_or_lost_state(self):
        for state in (snapshot(track="Other"), snapshot(guest="Hidden"), snapshot(duet=True),
                      snapshot(enabled=True), snapshot(track="Demo", previews=1),
                      snapshot(sent=True), snapshot(track="Demo", screen="card", previews=1),
                      snapshot(track="Demo", previews=2), snapshot(track="Demo", screen="unknown")):
            with self.subTest(state=state), self.assertRaises(ValueError):
                advance(state, False)

    def test_no_second_preview_after_return(self):
        row = snapshot(track="Demo", previews=1, readback="Demo/", screen="card")
        self.assertEqual(advance(row, False), ("back", None))
        row["screen"] = "edit"
        self.assertIsNone(advance(row, False))
        row["track"] = ""
        with self.assertRaises(ValueError):
            advance(row, False)

    @unittest.skipUnless(desk.driver() or os.getenv("RUNNER_OS") == "Linux", "ChromeDriver unavailable")
    def test_local_chrome(self):
        def fixture(call, element, folder):
            page = folder / "release.html"
            page.write_text(PAGE, encoding="utf-8")
            for duet in (False, True):
                call("POST", "/url", {"url": page.as_uri()})
                seen = []
                for _ in range(6):
                    self.assertEqual(call("GET", "/url"), page.as_uri())
                    state = call("POST", "/execute/sync", {"args": [], "script": """
                    const get = id => document.getElementById(id);
                    return {track:get('track').value, duet:get('duet').checked,
                        enabled:!get('guest').disabled, required:get('guest').required,
                        guest:get('guest').value, sent:!!document.body.dataset.sent,
                        screen:get('card').hidden?'edit':'card',
                        previews:Number(get('preview').dataset.count||0),
                        readback:document.querySelector('output').textContent};
                    """})
                    action = advance(state, duet)
                    if action is None:
                        break
                    key, value = action
                    seen.append(key)
                    path = element("#" + key)
                    if value is None:
                        call("POST", path + "/click", {})
                    else:
                        call("POST", path + "/value", {"text": value})
                else:
                    self.fail("Did not return to the verified form")
                self.assertEqual(seen, ["track"] + (["duet", "guest"] if duet else [])
                                 + ["preview", "back"])
            return True

        with patch.object(desk, "_test_product", fixture):
            self.assertTrue(desk.inspect_product())
