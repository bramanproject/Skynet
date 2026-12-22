"""Independent acceptance examples for interruption of the local form only."""
import os
import unittest
from unittest.mock import patch

from pilots.release_tabs import fill
from pilots.release_resume import resume


def checkpoints(duet):
    """Build expected next steps without running the candidate or its parser."""
    fields = dict(track="", duet=False, enabled=False, required=False, guest="",
                  screen="edit", previews=0, sent=False, readback="")
    changes = [(("track", "Demo"), {"track": "Demo"})]
    if duet:
        changes.extend([
            (("duet", None), dict(duet=True, enabled=True, required=True)),
            (("guest", "Guest"), {"guest": "Guest"}),
        ])
    changes.append((("preview", None), dict(previews=1, readback="Demo/Guest" if duet else "Demo/")))
    confirmed = ()
    for step, update in changes:
        yield confirmed, fields.copy(), step
        fields.update(update)
        confirmed += (step[0],)
    yield confirmed, fields.copy(), None


class ReleaseResume(unittest.TestCase):
    def test_existing_fill_rejects_partially_completed_form(self):
        journal, state, expected = list(checkpoints(True))[1]
        with self.assertRaises(ValueError):
            fill(state.copy, self.fail, True)
        self.assertEqual(resume(state, duet=True, confirmed=journal, pending=False), expected)

    def test_each_checkpoint_and_crossed_snapshot(self):
        for duet in (False, True):
            examples = list(checkpoints(duet))
            for journal, _, expected in examples:
                for observed, state, _ in examples:
                    before = state.copy()
                    with self.subTest(duet=duet, confirmed=journal, observed=observed):
                        if observed == journal:
                            self.assertEqual(resume(state, duet=duet, confirmed=journal,
                                                    pending=False), expected)
                        else:
                            with self.assertRaises(ValueError):
                                resume(state, duet=duet, confirmed=journal, pending=False)
                        self.assertEqual(state, before)

    def test_unknown_outcome_never_replays_even_if_fields_look_unchanged(self):
        for journal, state, _ in checkpoints(True):
            for pending in (True, None, 0):
                with self.assertRaises(ValueError):
                    resume(state, duet=True, confirmed=journal, pending=pending)

    def test_reject_reordered_or_foreign_steps_and_damaged_snapshot(self):
        journal, state, _ = list(checkpoints(True))[2]
        for wrong in (journal[::-1], ("track", "track"), ("track", "submit"), list(journal)):
            with self.assertRaises(ValueError):
                resume(state, duet=True, confirmed=wrong, pending=False)
        for change in (dict(sent=True), dict(guest="Other"), dict(track="Lost"),
                       dict(enabled=False), dict(screen="card"), dict(extra=True)):
            with self.assertRaises(ValueError):
                resume(dict(state, **change), duet=True, confirmed=journal, pending=False)
        del state["enabled"]
        with self.assertRaises(ValueError):
            resume(state, duet=True, confirmed=journal, pending=False)

    def test_only_verified_return_is_complete(self):
        journal, state, _ = list(checkpoints(True))[-1]
        for change in (dict(readback="Demo/"), dict(screen="card"),
                       dict(previews=True), dict(previews=2), dict(guest="")):
            with self.assertRaises(ValueError):
                resume(dict(state, **change), duet=True, confirmed=journal, pending=False)

    def test_isolated_chrome_continues_after_track(self):
        from pilots import browser_desk, release_tabs

        if not browser_desk.driver() and os.getenv("RUNNER_OS") != "Linux":
            self.skipTest("ChromeDriver unavailable")

        def continue_after_track(read, apply, duet):
            self.assertEqual(read()["track"], "")
            apply("track", "Demo")
            self.assertEqual(read()["track"], "Demo")
            journal = ("track",)
            for recorded, expected_state, expected in list(checkpoints(duet))[1:]:
                self.assertEqual(journal, recorded)
                state = read()
                self.assertEqual(state, expected_state)
                step = resume(state, duet=duet, confirmed=journal, pending=False)
                self.assertEqual(step, expected)
                if step is None:
                    return True
                self.assertNotIn(step[0], journal)
                apply(*step)
                journal += (step[0],)
            self.fail("Missing verified return")

        def fixture(call, element, folder):
            with patch.object(release_tabs, "fill", continue_after_track):
                for duet in (False, True):
                    self.assertTrue(release_tabs.run(call, element, folder, duet))
            return True

        with patch.object(browser_desk, "_test_product", fixture):
            self.assertTrue(browser_desk.inspect_product())
