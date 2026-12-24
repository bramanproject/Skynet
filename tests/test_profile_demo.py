"""Controller faults without additional browser launches."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilots import profile_demo as demo
from test_release_resume import checkpoints


class ProfileDemo(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.grant = demo._enroll(self.root, 1)
        self.actions = []
        self.clear = True
        self.row = 0

    def call(self, method, path, data=None):
        if path in ("/window", "/window/handles"):
            return "tab" if path == "/window" else ["tab"]
        if path == "/url":
            return (self.root / "edit.html").as_uri()
        if path == "/execute/sync":
            code = data["script"]
            if code == demo.OBSERVE:
                return [self.clear, list(checkpoints(False))[self.row][1] if self.clear else None]
            if code == demo.READ:
                raise TimeoutError("Separate form read unavailable")
            if code.startswith("return "):
                return self.clear
            self.clear = code.endswith("true")
            return
        self.actions.append(path)
        self.row += 1

    def test_handoff_checks_again_after_revocation_or_lost_draft(self):
        for fault in ("revoked", "lost", "normal"):
            with self.subTest(fault=fault):
                self.actions.clear()
                self.clear = True
                self.row = 0
                self.grant = demo._enroll(self.root, 2)
                def operator(event):
                    self.assertEqual(event, "handoff")
                    self.assertEqual(self.actions, ["#track/value"])
                    if fault == "revoked":
                        demo._db(self.root, demo.pc.revoke, *self.grant[:2])
                    if fault == "lost":
                        self.row = 0
                batch = (self.root, self.grant, "handoff", operator)
                with patch.object(demo, "verify_card") as card:
                    if fault == "normal":
                        self.assertTrue(demo.run(self.call, str, self.root, batch))
                        self.assertEqual(self.actions, ["#track/value", "#preview/click"])
                        card.assert_called_once()
                    else:
                        with self.assertRaises(ValueError):
                            demo.run(self.call, str, self.root, batch)
                        self.assertEqual(self.actions, ["#track/value"])
                        card.assert_not_called()
                demo._db(self.root, demo.pc.revoke, *self.grant[:2])

    def test_observed_challenge_survives_unavailable_form_read(self):
        self.clear = False
        with self.assertRaisesRegex(ValueError, "Owner handoff required"):
            demo.run(self.call, str, self.root, (self.root, self.grant, "write", None))
        self.assertFalse(self.actions)
        with self.assertRaisesRegex(ValueError, "awaiting"):
            demo._db(self.root, demo.pc.authorized, *self.grant)

    def test_second_profile_cannot_inherit_a_draft(self):
        self.row = 1
        with self.assertRaises(ValueError):
            demo.run(self.call, str, self.root, (self.root, self.grant, "blank", None))
        self.assertFalse(self.actions)

    def test_paused_or_revoked_profile_never_opens_chrome(self):
        with patch.object(demo.browser_desk, "_session") as launch:
            demo._db(self.root, demo.pc.pause, *self.grant, "confirmation")
            with self.assertRaises(ValueError):
                demo._open(self.root, self.grant, "resume")
            demo._db(self.root, demo.pc.revoke, *self.grant[:2])
            with self.assertRaises(ValueError):
                demo._open(self.root, self.grant, "resume")
            launch.assert_not_called()

    def test_no_more_browser_requests_after_handoff_expires(self):
        from unittest.mock import Mock
        call = Mock(side_effect=self.call)
        with patch("time.time_ns", return_value=1700000000000000000) as clock:
            second = demo._enroll(self.root, 2)
            def delay(_):
                clock.return_value += demo.pc.DEMO_SECONDS * 10**9
                call.reset_mock()
            with self.assertRaises(demo.pc.Expired):
                demo.run(call, str, self.root, (self.root, second, "handoff", delay))
            call.assert_not_called()
            self.assertEqual(self.actions, ["#track/value"])
            with patch.object(demo.browser_desk, "_session") as launch:
                with self.assertRaises(demo.pc.Expired):
                    demo._open(self.root, second, "resume")
                launch.assert_not_called()

    @unittest.skipUnless(demo.browser_desk.driver() or os.getenv("RUNNER_OS") == "Linux",
                         "ChromeDriver unavailable")
    def test_local_chrome_exits_on_late_operator_return(self):
        events = []
        with patch("time.time_ns", return_value=1700000000000000000) as clock:
            def late(event):
                events.append(event)
                clock.return_value += demo.pc.DEMO_SECONDS * 10**9
            with self.assertRaises(demo.pc.Expired):
                demo.handoff(late)
        self.assertEqual(events, ["handoff"])

    def test_slow_driver_cannot_open_an_expired_profile(self):
        desk = demo.browser_desk
        with (patch.object(desk, "driver", return_value="fixture"),
              patch.object(desk.subprocess, "Popen") as process,
              patch.object(desk.http.client, "HTTPConnection") as connection,
              patch("time.time_ns", return_value=1700000000000000000) as clock):
            proc = process.return_value.__enter__.return_value
            proc.poll.return_value = None
            client = connection.return_value
            reply = client.getresponse.return_value
            reply.status = 200
            def ready():
                clock.return_value += demo.pc.DEMO_SECONDS * 10**9
                return b'{"value":{"ready":true}}'
            reply.read.side_effect = ready
            grant = demo._enroll(self.root, 2)
            with self.assertRaises(demo.pc.Expired):
                demo._open(self.root, grant, "blank")
            self.assertEqual([c.args[:2] for c in client.request.call_args_list],
                             [("GET", "/status")])
            proc.terminate.assert_called_once()
