import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from pilots import profile_checkpoint as pc
from test_release_resume import checkpoints


class ProfileCheckpoint(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "profile.db"
        self.sha = "a"*40
        self.first = (1, self.call(pc.enroll, 1, self.sha, duet=False), self.sha)
        self.second = (2, self.call(pc.enroll, 2, self.sha, duet=True), self.sha)
        self.before, self.after, self.finished = [x[1] for x in checkpoints(False)]

    def call(self, action, *args, **kw):
        with closing(sqlite3.connect(self.path)) as db:
            return action(db, *args, **kw)

    def inspect(self, session, state, **kw):
        return self.call(pc.inspect, *session, state,
                         **dict({"pending":False, "challenge_clear":True}, **kw))

    def test_grants_stay_separate_across_restart_and_revocation(self):
        self.assertEqual(self.inspect(self.first, self.after, verified_control="track"), ("preview", None))
        self.assertEqual(self.inspect(self.second, self.before), ("track", "Demo"))
        for bad in ((2, self.first[1], self.sha), (1, self.first[1], "b"*40),
                    (True, self.first[1], self.sha)):
            with self.assertRaises(ValueError):
                self.inspect(bad, self.after)
        with self.assertRaises(ValueError):
            self.call(pc.enroll, 1, self.sha, duet=False)
        self.assertTrue(self.call(pc.revoke, *self.first[:2]))
        new = (1, self.call(pc.enroll, 1, self.sha, duet=False), self.sha)
        self.assertFalse(self.call(pc.revoke, *self.first[:2]))
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.after)
        self.assertEqual(self.inspect(new, self.before), ("track", "Demo"))
        self.assertEqual(self.inspect(self.second, self.after, verified_control="track"), ("duet", None))

    def test_no_duplicate_or_unconfirmed_progress(self):
        for state, kwargs in [(self.before, {"verified_control":"track"}),
                              (self.after, {"verified_control":"track","pending":True}),
                              (self.after, {"verified_control":"preview"})]:
            with self.assertRaises(ValueError):
                self.inspect(self.first, state, **kwargs)
        self.assertEqual(self.inspect(self.first, self.before), ("track","Demo"))
        self.inspect(self.first, self.after, verified_control="track")
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.after, verified_control="track")
        self.assertIsNone(self.inspect(self.first, self.finished, verified_control="preview"))
        self.assertIsNone(self.inspect(self.first, self.finished))

    def test_confirmation_survives_restart_and_requires_observed_clearance(self):
        ticket = self.call(pc.pause, *self.first, "confirmation")
        self.assertEqual(ticket, self.call(pc.pause, *self.first, "confirmation"))
        for opts in ({}, {"owner_ticket":"wrong"}, {"owner_ticket":ticket}, {"owner_ticket":ticket, "owner_verified":1},
                     {"owner_ticket":ticket, "owner_verified":True, "challenge_clear":False},
                     {"owner_ticket":ticket, "owner_verified":True, "verified_control":"track"},
                     {"owner_ticket":ticket, "owner_verified":True, "pending":True}):
            with self.assertRaises(ValueError):
                self.inspect(self.first, self.before, **opts)
        self.assertEqual(self.inspect(self.first, self.before, owner_ticket=ticket, owner_verified=True), ("track","Demo"))
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.before, owner_ticket=ticket, owner_verified=True)

    def test_changed_challenge_and_competing_returns(self):
        old = self.call(pc.pause, *self.first, "confirmation")
        live = self.call(pc.pause, *self.first, "captcha")
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.before, owner_ticket=old, owner_verified=True)
        with self.assertRaises(ValueError):
            self.inspect(self.second, self.before, owner_ticket=live, owner_verified=True)
        def resolve(_):
            try:
                self.inspect(self.first, self.before, owner_ticket=live, owner_verified=True)
                return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(resolve, range(12))), 1)

    def test_revocation_overrides_owner_return(self):
        ticket = self.call(pc.pause, *self.first, "captcha")
        self.call(pc.revoke, *self.first[:2])
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.before, owner_ticket=ticket, owner_verified=True)

    def test_full_duet_roundtrip(self):
        previous = None
        for _, state, suggestion in checkpoints(True):
            self.assertEqual(self.inspect(self.second, state, verified_control=previous), suggestion)
            previous = suggestion[0] if suggestion else None

    def test_observation_itself_latches_a_handoff(self):
        for unclear in (1, None, False):
            with self.assertRaises(ValueError):
                self.inspect(self.first, self.before, challenge_clear=unclear)
            with self.assertRaises(ValueError):
                self.inspect(self.first, self.before)
            ticket = self.call(pc.pause, *self.first, "confirmation")
            with self.assertRaises(ValueError):
                self.inspect(self.first, self.before, owner_ticket=ticket)
            self.assertEqual(self.inspect(self.first, self.before, owner_ticket=ticket,
                                          owner_verified=True), ("track", "Demo"))

    def test_old_generation_cannot_open_a_new_blank_profile(self):
        self.call(pc.authorized, *self.first)
        self.call(pc.revoke, *self.first[:2])
        new = self.call(pc.enroll, 1, self.sha, duet=False)
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.inspect(self.first, self.before)
        self.call(pc.pause, 1, new, self.sha, "confirmation")
        with self.assertRaisesRegex(ValueError, "awaiting"):
            self.call(pc.authorized, 1, new, self.sha)

    def test_handoff_cannot_hide_a_change_or_a_damaged_ticket(self):
        ticket = self.call(pc.pause, *self.first, "captcha")
        with self.assertRaises(ValueError):
            self.inspect(self.first, self.after, owner_ticket=ticket, owner_verified=True)
        with self.assertRaises(ValueError):
            self.call(pc.authorized, *self.first)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE demo_profiles SET ticket='' WHERE profile=1")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            self.inspect(self.first, self.before, owner_ticket="", owner_verified=True)

    def test_swapped_or_erased_owner_confirmation_stays_blocked(self):
        self.call(pc.pause, *self.first, "captcha")
        other = self.call(pc.pause, *self.second, "captcha")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE demo_profiles SET ticket=? WHERE profile=1", (other,))
            db.commit()
            with self.assertRaisesRegex(ValueError, "Damaged"):
                self.inspect(self.first, self.before, owner_ticket=other, owner_verified=True)
            db.execute("UPDATE demo_profiles SET ticket=NULL,waiting=NULL WHERE profile=1")
            db.commit()
            with self.assertRaisesRegex(ValueError, "Damaged"):
                self.call(pc.authorized, *self.first)
            self.assertEqual(self.call(pc.pause, *self.second, "captcha"), other)

    def test_recovered_snapshot_must_match_current_authorization(self):
        earlier = self.call(pc.pause, *self.first, "confirmation")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TEMP TABLE saved AS SELECT * FROM demo_profiles WHERE profile=1")
            current = self.call(pc.pause, *self.first, "captcha")
            for revoked in (False, True):
                if revoked:
                    self.assertTrue(self.call(pc.revoke, *self.first[:2]))
                db.execute("INSERT OR REPLACE INTO demo_profiles SELECT * FROM saved")
                db.commit()
                for identifier in (earlier, current):
                    with self.assertRaises(ValueError):
                        self.inspect(self.first, self.before, owner_ticket=identifier, owner_verified=True)
                with self.assertRaises(ValueError):
                    self.call(pc.authorized, *self.first)
            self.call(pc.authorized, *self.second)

    def test_deadline_is_fixed_and_terminal_across_connection_and_clock_changes(self):
        from unittest.mock import patch
        start = 1700000000000000000
        self.assertTrue(self.call(pc.revoke, *self.first[:2]))
        with patch("time.time_ns", return_value=start) as clock:
            new = (1, self.call(pc.enroll, 1, self.sha, duet=False), self.sha)
            clock.return_value = start + pc.DEMO_SECONDS * 10**9 - 1
            self.call(pc.authorized, *new)
            ticket = self.call(pc.pause, *new, "confirmation")
            clock.return_value += 1
            with self.assertRaises(pc.Expired):
                self.inspect(new, self.before, owner_ticket=ticket, owner_verified=True)
            clock.return_value = start
            for operation in (pc.live, pc.authorized):
                with self.assertRaises(pc.Expired):
                    self.call(operation, *new)
            self.assertTrue(self.call(pc.revoke, *new[:2]))
            replacement = self.call(pc.enroll, 1, self.sha, duet=False)
            self.assertNotEqual(replacement, new[1])
            self.call(pc.authorized, 1, replacement, self.sha)
        self.call(pc.authorized, *self.second)

    def test_clock_before_issue_or_edited_deadline_cannot_extend_access(self):
        from unittest.mock import patch
        with patch("time.time_ns", return_value=1), self.assertRaises(pc.Expired):
            self.call(pc.authorized, *self.first)
        with self.assertRaises(pc.Expired):
            self.call(pc.pause, *self.first, "captcha")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE demo_profiles SET until_ns=until_ns+1 WHERE profile=2")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            self.call(pc.live, *self.second)
