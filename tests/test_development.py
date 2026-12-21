from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import os
import unittest
from unittest.mock import Mock,patch

from skynet_runtime import development as dev, workshop, release, reproduce, direct_chat
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class Development(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.store = Store(Path(t.name)/"db")
        self.addCleanup(self.store.close)
        env = patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":"a"*40,"TELEGRAM_ALLOWED_USER_IDS":"42",
            "TELEGRAM_BOT_TOKEN":"dummy","DEEPSEEK_API_KEY":"dummy","SKYNET_GITHUB_TOKEN":"dummy",
            "RAILWAY_GIT_BRANCH":release._BRANCH},clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.s = Settings.from_env()
        self.now = datetime.now(timezone.utc)

    def seed_precision(self):
        # Exercise the replay path even when the current model has no false positives.
        with self.store.db:
            workshop._save(self.store,42,dict(enabled=True,revision="a"*40,
                ideas={"examined":1},text_lab={"cycle":{"approved":True, "scores":{
                    "en":{"after":dict(false=2,wrong=0,missed=0)}}}}))

    def test_signal_heartbeat_dedup_restart_and_pause(self):
        self.seed_precision()
        with self.assertLogs("skynet",level="INFO") as output:
            dev.publish(self.store,self.s,self.now)
            other = Store(self.store.path)
            self.addCleanup(other.close)
            dev.publish(other,self.s,self.now+timedelta(minutes=5))
            dev.publish(other,self.s,self.now+timedelta(hours=1))
            other.set_paused(True)
            dev.publish(other,self.s,self.now+timedelta(hours=2))
        events = [x for x in output.output if "DevSignal v1" in x]
        reviews = [x for x in output.output if "MentorSignal v1" in x]
        self.assertEqual(len(events),2)
        self.assertEqual(len(reviews),2)
        self.assertRegex(reviews[0],r"MentorSignal v1 sha=a{40} reader=0 coverage=0 lab=0 precision=2$")
        self.assertRegex(events[0],r"DevSignal v1 sha=a{40} code=precision count=2 replay=[0-9a-f]{64}$")
        with self.assertRaises(PermissionError):
            dev.panel(self.store,self.s,7)

    def test_real_lab_reports_remaining_misses_without_false_alarm(self):
        workshop.control(self.store,self.s,42,1,True)
        with self.assertLogs("skynet",level="INFO") as log:
            dev.publish(self.store,self.s,self.now)
        self.assertEqual(len(log.output),1)
        self.assertIn("code=recall count=12 replay=none", log.output[0])

    def _race_feed(self, initially_ready, changes):
        from dataclasses import replace
        from skynet_runtime import engineering, source_audit, text_lab
        settings = replace(self.s, project_feed=False, extra_feeds=("dev",))
        writer = Store(self.store.path)
        self.addCleanup(writer.close)
        stamp = int(self.now.timestamp()) - 120
        def settle(ready):
            nonlocal stamp
            stamp += 30
            def change(state):
                state.update(status="ok", attempt=stamp, success=stamp,
                             dry_runs=0 if ready else 4,
                             stats=dict(read=int(ready), fresh=int(ready), match=int(ready)),
                             signals=[["example", stamp+900, ["video"]]] if ready else [])
                source_audit.record(state, stamp)
                return True
            writer.update_market(change, "dev")

        settle(initially_ready)
        yesterday = self.now - timedelta(days=1)
        prior = dict(epoch=[yesterday.date().isoformat(), "a"*40], checks={
            "dev": dict(reason="empty", day=yesterday.date().isoformat(),
                        failed=[], attempt=int(yesterday.timestamp()), escalated=False)})
        with self.store.db:
            workshop._save(self.store, 42, dict(enabled=True, engineering=prior, skill={"profile":7}))
        advance = engineering.advance
        def interleave(*args):
            result = advance(*args)
            if changes:
                settle(changes.pop(0))
            return result
        clean = dict(text_lab=dict(candidate=dict(false=0, wrong=0, missed=0)))
        with patch.object(engineering,"advance",side_effect=interleave) as probe, patch.object(
                text_lab,"review",return_value=clean) as lab:
            workshop.tick(self.store, settings, 42)
            lab.assert_called_once()
        return settings, workshop.state(writer,42), probe.call_count

    def test_recovery_during_workshop_revokes_stale_mentor(self):
        settings, data, calls = self._race_feed(False, [True])
        self.assertEqual(dev.mentor_signal(data)["coverage"], 0)
        self.assertNotIn("dev", data["engineering"]["checks"])
        self.assertEqual(data["ideas"]["projects"], 1)
        self.assertEqual(dev.select(data), ("observe",0))
        self.assertEqual(calls, 2)

    def test_loss_during_workshop_reaches_development_once(self):
        settings, data, calls = self._race_feed(True, [False])
        self.assertEqual(dev.select(data), ("coverage",1))
        self.assertEqual(dev.mentor_signal(data)["coverage"], 0)
        self.assertEqual(calls, 2)
        with self.assertLogs("skynet", level="INFO") as log:
            dev.publish(self.store, settings, self.now)
            dev.publish(self.store, settings, self.now)
        self.assertEqual(len(log.output), 1)
        self.assertTrue(log.output[0].endswith("code=coverage count=1 replay=none"))

    def test_repeated_feed_conflict_defers_signals_but_not_rollback(self):
        from skynet_runtime import skill_cycle
        with self.assertLogs("skynet", level="WARNING"), patch.object(
                skill_cycle, "advance", side_effect=ValueError) as validate:
            settings, data, calls = self._race_feed(False, [True, False])
            validate.assert_called_once()
        self.assertEqual(data["skill"], {})
        self.assertIsNone(data["ideas"])
        self.assertTrue(data["engineering"]["pending"])
        self.assertEqual(calls, 2)
        with patch.object(dev.LOG, "info") as log:
            dev.publish(self.store, settings, self.now)
            log.assert_not_called()
        self.assertIn("следующем цикле", dev.panel(self.store, settings, 42))
        workshop.tick(self.store, settings, 42)
        latest = workshop.state(self.store,42)
        self.assertEqual(dev.select(latest), ("coverage",1))
        self.assertEqual(dev.mentor_signal(latest)["coverage"], 0)
        with self.assertLogs("skynet", level="INFO") as log:
            dev.publish(self.store, settings, self.now)
        self.assertTrue(any(row.endswith("code=coverage count=1 replay=none") for row in log.output))

    def test_coverage_and_reader_priority(self):
        check = dict(reason="stale",failed=[])
        data = dict(engineering=dict(checks={"dev":check}),text_lab=dict(candidate={}))
        self.assertEqual(dev.select(data),("coverage",1))
        check["failed"]=["test"]
        self.assertEqual(dev.select(data),("reader",1))

    def test_github_fresh_ref_checks_only(self):
        with patch.object(release,"_fetch_head",return_value=("http-401",None)):
            for minute in (0,1,59):
                release.check_head(self.store,self.now+timedelta(minutes=minute),self.s)
            self.assertIsNone(self.store.claim_notification())
            for hour in (1,2,3):
                release.check_head(self.store,self.now+timedelta(hours=hour),self.s)
        bot = TelegramBot(self.s,self.store)
        bot.send = Mock()
        self.assertTrue(bot.deliver_one())
        self.assertFalse(bot.deliver_one())
        bot.send.assert_called_once()
        self.assertEqual(bot.send.call_args.args[0],42)
        self.assertNotIn("dummy",bot.send.call_args.args[1])

    def test_chat_access_error_does_not_repeat_or_expose_text(self):
        self.store.set_chat_access(42,True)
        with patch.object(direct_chat.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value.status = 401
            for key in (11,12):
                with self.assertRaisesRegex(RuntimeError,"401"):
                    direct_chat._request(self.store,self.s,42,key,[{"content":"private example"}],False)
        item = self.store.claim_notification()
        self.assertIn("DeepSeek",item["message"])
        self.assertNotIn("private",item["message"])
        self.assertIsNone(self.store.claim_notification())

    def test_recovery_rearms_and_rate_limits_are_silent(self):
        for code in (429,503,403):
            dev.access(self.store,self.s,"github",code)
        self.assertIsNone(self.store.claim_notification())
        for code in (402,402,200,402):
            dev.access(self.store,self.s,"deepseek",code)
        self.assertEqual(self.store.status()["notifications"],{"pending":2})

    def test_generated_regressions_are_local_and_reproducible(self):
        cases = reproduce.reproduce()
        source = reproduce.source()
        self.assertEqual(source.count("def test_case_"),len(cases))
        self.assertEqual(source,reproduce.source())
        compile(source,"regressions.py","exec")

    def test_worker_wakes_local_reviewer_once_on_commit_only(self):
        from threading import Event
        from skynet_runtime.main import _worker_loop
        for kind,fail,stale,expected in [
            ("project_rss",False,False,True), ("director_trial",True,False,True),
            ("deepseek_chat",False,False,True), ("owner_brief",False,False,False),
            ("desk_review",True,True,False), ("work_probe",False,True,False),
        ]:
            with self.subTest(kind=kind):
                stop,wake = Event(),Event()
                agent = Mock()
                def execute(job):
                    stop.set()
                    if stale:
                        self.store.finish_job(job["id"],"already settled",job["lease_generation"])
                    if fail:
                        raise ValueError("test failure")
                    return "private answer"
                agent.run_job.side_effect = execute
                self.store.enqueue(kind,{},lane="research")
                _worker_loop(1,self.store,agent,None,self.s,Mock(),stop,wake)
                self.assertEqual(wake.is_set(),expected)
                agent.run_job.assert_called_once()
                self.assertIsNone(self.store.next_job())

    def test_mentor_not_masked_by_unrelated_priority(self):
        data = {"engineering":{"checks":{"dev":{"reason":"empty","failed":[],"escalated":True}}},
                "text_lab":{"cycle":{"approved":True,"scores":{"ru":{"before":{"false":2},"after":{"false":2}}}}}}
        self.assertEqual(dev.select(data),("coverage",1))
        self.assertEqual(dev.mentor_signal(data),dict(reader=0,coverage=1,lab=0,precision=2))
        cycle = data["text_lab"]["cycle"]
        cycle["scores"]["ru"]["after"]["false"] = 1
        self.assertEqual(dev.mentor_signal(data)["precision"], 1)
        cycle["approved"] = False
        self.assertEqual(dev.mentor_signal(data)["precision"], 2)
        cycle["approved"] = True
        cycle["scores"]["ru"]["after"]["false"] = 0
        self.assertEqual(dev.mentor_signal(data)["precision"],0)

    def test_mentor_change_and_resolution_even_without_new_primary_task(self):
        workshop.control(self.store,self.s,42,1,True)
        data = workshop.state(self.store,42)
        data["ideas"] = {"examined":0}
        check = {"reason":"stale","failed":[],"escalated":True}
        data["engineering"] = {"checks":{"dev":check}}
        data["text_lab"] = {"candidate":{"false":0,"wrong":0,"missed":0}}
        with self.assertLogs("skynet",level="INFO") as log:
            for escalated in (True,True,False,False):
                check["escalated"] = escalated
                with self.store._db_lock,self.store.db:
                    workshop._save(self.store,42,data)
                dev.publish(self.store,self.s,self.now)
        notices = [x for x in log.output if "MentorSignal" in x]
        self.assertEqual(len(notices),2)
        self.assertIn("coverage=1",notices[0])
        self.assertIn("coverage=0",notices[1])

    def test_mentor_transitions_do_not_delay_or_duplicate_primary_after_restart(self):
        data = dict(enabled=True, revision="a"*40, ideas={"projects":0, "project_feeds":{"dev":0}},
                    engineering={"checks":{"dev":dict(reason="empty", failed=[])}},
                    text_lab={"candidate":dict(false=0, wrong=0, missed=0)})
        with self.assertLogs("skynet", level="INFO") as log:
            for minute, active in ((0, True), (10, False), (20, True), (59, True),
                                   (60, True), (79, True), (80, True)):
                data["engineering"]["checks"]["dev"]["escalated"] = active
                with self.store.db:
                    workshop._save(self.store, 42, data)
                now = self.now + timedelta(minutes=minute)
                dev.publish(self.store, self.s, now)
                other = Store(self.store.path)
                try:
                    dev.publish(other, self.s, now)
                finally:
                    other.close()
                primary = [x for x in log.output if "DevSignal v1" in x]
                reviews = [x for x in log.output if "MentorSignal v1" in x]
                self.assertEqual(len(primary), 1 + int(minute >= 60))
                self.assertEqual(len(reviews), sum(t <= minute for t in (0, 10, 20, 80)))
        self.assertTrue(all(x.endswith("code=coverage count=1 replay=none") for x in primary))
        self.assertEqual([x.split("coverage=")[1][0] for x in reviews], list("1011"))

    def test_legacy_clock_and_mentor_only_change_do_not_rebuild_replay(self):
        import json
        data = dict(enabled=True, revision="a"*40, ideas={"projects":1, "project_feeds":{"dev":0, "fl":1}},
                    engineering={"checks":{"dev":dict(reason="empty", failed=[], escalated=True)}},
                    text_lab={"candidate":dict(false=1, wrong=0, missed=0)})
        record = dict(sha=data["revision"], code="precision", count=1,
                      mentor=dev.mentor_signal(data))
        old = dict(record=record, at=int(self.now.timestamp()))
        with self.store.db:
            workshop._save(self.store, 42, data)
            self.store.db.execute("INSERT INTO settings VALUES(?,?)", (dev.KEY, json.dumps(old)))
        with patch.object(reproduce, "source", wraps=reproduce.source) as source, self.assertLogs("skynet") as log:
            dev.publish(self.store, self.s, self.now + timedelta(minutes=5))
            data["engineering"]["checks"]["dev"]["escalated"] = False
            with self.store.db:
                workshop._save(self.store, 42, data)
            dev.publish(self.store, self.s, self.now + timedelta(minutes=15))
            source.assert_not_called()
            dev.publish(self.store, self.s, self.now + timedelta(hours=1))
            source.assert_called_once()
        self.assertEqual(len(log.output), 2)
        self.assertIn("coverage=0", log.output[0])
        self.assertRegex(log.output[1], r"code=precision count=1 replay=[0-9a-f]{64}$")

    def test_primary_change_does_not_repeat_mentor_or_hide_revision_change(self):
        data = dict(enabled=True, revision="a"*40, ideas={"projects":0, "project_feeds":{"dev":0}},
                    engineering={"checks":{"dev":dict(reason="empty", failed=[], escalated=True)}},
                    text_lab={"candidate":dict(false=0, wrong=0, missed=1)})
        with self.assertLogs("skynet", level="INFO") as log:
            for minute, projects, sha in ((0,0,"a"), (10,1,"a"), (20,1,"b")):
                data["ideas"]["projects"] = projects
                data["revision"] = sha*40
                with self.store.db:
                    workshop._save(self.store, 42, data)
                with patch.object(dev, "installed_revision", return_value=data["revision"]):
                    dev.publish(self.store, self.s, self.now + timedelta(minutes=minute))
        self.assertEqual(sum("DevSignal v1" in x for x in log.output), 3)
        self.assertEqual([x.split("sha=")[1][:40] for x in log.output if "MentorSignal v1" in x],
                         ["a"*40, "b"*40])

    def test_publish_rechecks_changed_snapshot_after_concurrent_replay(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier, Event
        self.seed_precision()
        other = Store(self.store.path)
        self.addCleanup(other.close)
        started = Barrier(3, timeout=10)
        resume = Event()
        original = reproduce.source

        def delayed():
            started.wait()
            self.assertTrue(resume.wait(10))
            return original()

        with patch.object(reproduce, "source", side_effect=delayed), patch.object(dev.LOG, "info") as log:
            with ThreadPoolExecutor(2) as pool:
                pending = [pool.submit(dev.publish, db, self.s, self.now) for db in (self.store, other)]
                try:
                    started.wait()
                    data = workshop.state(other, 42)
                    data["ideas"] = dict(projects=0, project_feeds={"dev":0})
                    data["engineering"] = dict(checks={"dev":dict(reason="empty", failed=[], escalated=True)})
                    with other._db_lock, other.db:
                        workshop._save(other, 42, data)
                finally:
                    resume.set()
                for future in pending:
                    future.result()
            messages = [c.args[0] % c.args[1:] for c in log.call_args_list]
            self.assertEqual(len(messages), 2)
            self.assertIn("MentorSignal v1", messages[0])
            self.assertIn("coverage=1", messages[0])
            self.assertTrue(messages[1].endswith("code=coverage count=1 replay=none"))
            dev.publish(other, self.s, self.now)
            self.assertEqual(log.call_count, 2)

    def test_switch_to_precision_builds_replay_once_outside_transaction(self):
        import hashlib
        self.seed_precision()
        current = workshop.state(self.store, 42)
        with self.store.db:
            workshop._save(self.store, 42, dict(current, engineering={"unavailable":True}))
        other = Store(self.store.path)
        self.addCleanup(other.close)
        original_due = dev._due
        original_source = reproduce.source

        def switch(store, record, stamp):
            decision = original_due(store, record, stamp)
            if record["code"] == "reader":
                with other.db:
                    workshop._save(other, 42, current)
            return decision

        def generate():
            self.assertFalse(self.store.db.in_transaction)
            return original_source()

        with patch.object(dev, "_due", side_effect=switch), patch.object(
                reproduce, "source", side_effect=generate) as source, self.assertLogs("skynet") as log:
            dev.publish(self.store, self.s, self.now)
        source.assert_called_once()
        self.assertEqual(len(log.output), 2)
        self.assertIn("code=precision", log.output[1])
        self.assertTrue(log.output[1].endswith("replay="+hashlib.sha256(original_source().encode()).hexdigest()))

    def test_replay_does_not_publish_after_pause_disable_or_revision_change(self):
        self.seed_precision()
        current = workshop.state(self.store, 42)
        original = reproduce.source
        for change in ({"enabled":False}, {"revision":"b"*40}, {}):
            with self.store.db:
                workshop._save(self.store, 42, current)

            def interrupt():
                if change:
                    with self.store.db:
                        workshop._save(self.store, 42, dict(current, **change))
                else:
                    self.store.set_paused(True)
                return original()

            with patch.object(reproduce, "source", side_effect=interrupt) as source, patch.object(dev.LOG, "info") as log:
                dev.publish(self.store, self.s, self.now)
                source.assert_called_once()
                log.assert_not_called()
                self.assertIsNone(self.store.db.execute(
                    "SELECT value FROM settings WHERE key=?", (dev.KEY,)).fetchone())

    def test_signal_write_must_commit_before_logging(self):
        import sqlite3
        self.seed_precision()
        with patch.object(dev.LOG, "info") as log:
            for mode in ("IGNORE", "ABORT, 'disk error'"):
                self.store.db.execute(f"""
                    CREATE TEMP TRIGGER reject_signal BEFORE INSERT ON settings
                    WHEN NEW.key = '{dev.KEY}' BEGIN SELECT RAISE({mode}); END
                """)
                with self.assertRaises(sqlite3.IntegrityError):
                    dev.publish(self.store, self.s, self.now)
                self.store.db.execute("DROP TRIGGER reject_signal")
                log.assert_not_called()
                self.assertIsNone(self.store.db.execute(
                    "SELECT value FROM settings WHERE key=?", (dev.KEY,)).fetchone())
            dev.publish(self.store, self.s, self.now)
            dev.publish(self.store, self.s, self.now)
            self.assertEqual(log.call_count, 2)

    def test_coverage_explains_last_two_settled_reads_without_live_fetch(self):
        from dataclasses import replace
        from skynet_runtime import ideas, engineering, source_audit
        s = replace(self.s, project_feed=False, extra_feeds=("dev","contract"))
        def collect(state):
            for i in range(3):
                stamp = int(self.now.timestamp()) - (2-i)*1800
                state.update(status="ok", attempt=stamp, success=stamp, dry_runs=i+1, signals=[],
                             stats=dict(read=3, fresh=3, match=0, losses={"region":2,"kind":1}))
                source_audit.record(state, stamp)
            return True
        self.store.update_market(collect, "dev")
        data = dict(enabled=True, revision="a"*40,
                    text_lab={"candidate":{"false":4,"wrong":0,"missed":0}},
                    ideas=ideas.evaluate(self.store,s,self.now),
                    engineering=engineering.advance(self.store,s,{},self.now))
        self.assertEqual(dev.select(data), ("coverage",1))
        with patch.object(workshop,"state",return_value=data), patch.object(
                self.store,"market_state",side_effect=AssertionError):
            report = dev.panel(self.store,s,42)
            self.assertIn("регион 2/3 → 2/3", report)
            self.assertIn("тип занятости или формат работы 1/3 → 1/3", report)
            self.assertNotIn("контракты", report)
            self.assertIn("coverage — 1", report)

    def test_project_health_is_independent_of_vacancy_traffic(self):
        from dataclasses import replace
        from skynet_runtime import ideas
        s = replace(self.s,extra_feeds=("dev","contract","wwr"))
        stamp = int(self.now.timestamp())
        def snap(feed,rows,fresh=0):
            self.store.update_market(lambda state:state.update(status="ok",success=stamp,
                stats={"fresh":fresh},signals=rows) or True,feed)
        snap("contract",[["job",stamp+300,["video"]]],1)
        snap("dev",[])
        snap("wwr",[])
        checks = {"dev":{"reason":"empty","failed":[]},
                  "wwr":{"reason":"stale","failed":[],"escalated":True}}
        data = dict(engineering={"checks":checks},ideas=ideas.evaluate(self.store,s,self.now),
                    text_lab={"candidate":{"false":4,"wrong":0,"missed":1}})
        self.assertEqual(data["ideas"]["contracts"],1)
        self.assertEqual(dev.select(data),("coverage",1))
        self.assertEqual(dev.mentor_signal(data)["coverage"],0)
        del checks["dev"]
        self.assertEqual(dev.select(data),("precision",4))
        snap("contract",[])
        data["ideas"] = ideas.evaluate(self.store,s,self.now)
        self.assertEqual(dev.select(data),("precision",4))
        checks["dev"] = {"reason":"filtered","failed":[]}
        snap("dev",[["old",stamp,[]]],3)
        data["ideas"] = ideas.evaluate(self.store,s,self.now)
        self.assertEqual(data["ideas"]["project_fresh"],3)
        self.assertEqual(dev.select(data),("coverage",1))
        snap("dev",[["live",stamp+300,[]]],3)
        snap("contract",[["live",stamp+300,[]]],1)
        data["ideas"] = ideas.evaluate(self.store,s,self.now)
        self.assertEqual(data["ideas"]["contracts"],0)
        self.assertEqual(data["ideas"]["projects"],1)
        self.assertEqual(dev.select(data),("precision",4))
