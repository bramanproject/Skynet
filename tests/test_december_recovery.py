import json
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import test_autonomy, test_development, test_direct_chat, test_web_dialogue, test_portfolio
from skynet_runtime import (autonomy, bench, council, dev_engine, development, direct_chat, director_pr,
                            portfolio, reply_review, senior, telegram, workshop, continuation)


class Local(unittest.TestCase):
    setUp=test_autonomy.Progress.setUp

    def test_interrupted_experiment_never_earns_checks(self):
        for kind in ("media","classifier"):
            with patch.object(dev_engine,"permitted",side_effect=[True,True,False,True]):
                self.assertEqual(autonomy.execute(self.db,1,self.sha,kind,self.task),("stale",0))
            self.assertFalse(autonomy.read(self.db,"experiment:"+kind))
            with patch.object(dev_engine,"run",return_value=None):
                self.assertEqual(autonomy.execute(self.db,1,self.sha,kind,self.task),("stale",0))

    def test_decision_is_checked_against_live_policy(self):
        from skynet_runtime.director_core import memory
        self.assertIn("Режим PR включён",memory(self.db,1,"/decision","разработка PR",132))
        self.assertIn("приостановлена",memory(self.db,1,"/decision","разработка стоп",133))
        self.assertIn("приостановлена",memory(self.db,1,"/decision","разработка PR",132))
        self.assertFalse(director_pr.write_allowed(self.db,1))
        self.assertIn("приостановлена",reply_review.check(self.db,1,"Режим PR включён."))
        for _ in range(2):
            self.assertNotIn("переписка",reply_review.check(self.db,1,"Я помощник по продажам. переписка"))
        tickets=self.db.db.execute("SELECT value FROM settings WHERE key GLOB 'map-outbox:dev-*'").fetchall()
        self.assertEqual(len(tickets),2)
        self.assertNotIn("переписка",str([x[0] for x in tickets]))

    def test_cached_advice_is_counted_once(self):
        note=test_autonomy.Progress.note("queue",1)
        result=dict(model=senior.MODEL,status="completed",output=[dict(type="message",content=[
            dict(type="output_text",text=json.dumps(note))])],usage=dict(input_tokens=20,output_tokens=10))
        def pause():
            self.db.set_paused(True)
            return Mock(status=200,read=Mock(return_value=json.dumps(result).encode()))
        with patch.object(senior,"needs_expert",return_value=True),patch.object(senior.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.side_effect=pause
            def ask():
                return senior.decision(self.db,"queue","resolve",{},lambda:True)
            self.assertEqual(ask(),("deferred",None))
            self.db.set_paused(False)
            for _ in range(2):
                self.assertEqual(ask(),("done",note))
            self.assertEqual(conn.call_count,1)
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM settings WHERE key GLOB 'senior:*'").fetchone()[0],1)

    def test_rank_only_on_forecast(self):
        graph={0:(),1:(),2:(0,)}
        actual={0:4,1:1,2:2}
        estimate={0:1,1:2,2:4}
        self.assertEqual(bench.simulate(graph,actual,1,"shortest",estimates=estimate),(7,16))

    def test_gap_is_not_evidence_of_a_ramp(self):
        for rate in (24,25,30,60,120):
            for size in range(9,31):
                for sign in (-1,1):
                    stamps=[100*i+(4000 if i>=size//2 else 0) for i in range(size)]
                    for ramp in (True,False):
                        motion=[t+sign*(t/stamps[-1] if ramp else int(i>=size//2))*1000/rate for i,t in enumerate(stamps)]
                        self.assertEqual(abs(bench.drift(stamps,motion,rate,"pairs"))>.5,ramp)


class Signals(unittest.TestCase):
    setUp=test_development.Development.setUp
    seed_precision=test_development.Development.seed_precision

    def test_changed_feed_cancels_publication(self):
        self.seed_precision()
        data=workshop.state(self.store,42)
        snap=workshop._FeedSnapshot(self.store)
        snap.market_state("fl")
        with self.store.db:
            workshop._save(self.store,42,dict(data,feed_stamp=snap.fingerprint()))
        self.store.update_market(lambda d:d.update(status="ok") or True)
        development.publish(self.store,self.s,self.now)
        self.assertFalse(autonomy.read(self.store,development.KEY))

    def test_while_reading_do_not_promote_precision(self):
        self.seed_precision()
        self.store.update_market(lambda d:d.update(status="running",attempt=int(self.now.timestamp())) or True)
        snap=workshop._FeedSnapshot(self.store)
        snap.market_state("fl")
        with self.store.db:
            workshop._save(self.store,42,dict(workshop.state(self.store,42),feed_stamp=snap.fingerprint()))
        development.publish(self.store,self.s,self.now)
        self.assertFalse(autonomy.read(self.store,development.KEY))


class Prospects(unittest.TestCase):
    setUp=test_portfolio.Portfolio.setUp
    cycle=test_portfolio.Portfolio.cycle
    proof=test_portfolio.Portfolio.proof

    def test_interleaved_read_and_no_repeat(self):
        self.task["local_checks"]=["prospects"]
        with patch.object(portfolio.desk_loop,"projects",side_effect=[{"one":1},{},{"one":1}]):
            self.cycle()
        self.assertFalse(self.proof("prospects"))
        with patch.object(portfolio.skill_lab,"compare",wraps=portfolio.skill_lab.compare) as run:
            self.cycle()
            self.db.update_market(lambda d:d.update(status="error") or True)
            self.cycle()
            self.assertEqual(run.call_count,1)


class Private(unittest.TestCase):
    setUp=test_web_dialogue.PrivateDialogue.setUp
    call=test_web_dialogue.PrivateDialogue.call

    def test_private_turns_are_excluded_on_both_routes(self):
        self.msg.update(turns=[[" Разработка : hidden","answer"],["/DEV hidden","rejected"],["normal","ok"]])
        with patch.object(direct_chat,"_dialogue",return_value="Ответ") as model:
            for path in ("/api/owner","/owner-dialogue"):
                self.assertEqual(self.call(path,session=True)[1]["answer"],"Ответ")
                self.assertNotIn("hidden",str(model.call_args.args[4]))
                self.assertIn("normal",str(model.call_args.args[4]))


class Buttons(unittest.TestCase):
    setUp=test_direct_chat.Chat.setUp
    send=test_direct_chat.Chat.send

    def test_partial_delivery_owner_and_replay(self):
        self.send("/ai on")
        self.send("Как дела?",2)
        job=self.store.next_job()
        self.store.finish_job(job["id"],"а"*2200,job["lease_generation"],{42})
        bot=telegram.TelegramBot(self.bot.s,self.store)
        bot._api=Mock()
        bot.deliver_one()
        self.assertNotIn("reply_markup",bot._api.call_args.args[1])
        self.assertEqual(council.feedback(self.store)[0][2],0)
        bot.deliver_one()
        self.assertEqual(council.feedback(self.store)[0][2],1)
        keyboard=json.loads(bot._api.call_args.args[1]["reply_markup"])
        data=keyboard["inline_keyboard"][0][0]["callback_data"]
        def press(uid,kind="private"):
            bot._handle({"callback_query":{"id":"a","from":{"id":uid},"data":data,
                                           "message":{"chat":{"type":kind,"id":uid}}}})
        press(43)
        press(42,"group")
        self.assertIsNone(council.feedback(self.store)[0][3])
        press(42)
        self.assertEqual(council.feedback(self.store)[0][3],"+")
        press(42)
        self.assertIn("устарела",bot._api.call_args.args[1]["text"])

    def test_owner_choice_is_local_and_single_use(self):
        self.send("/ai on")
        self.send("Как дела?",2)
        job=self.store.next_job()
        body=reply_review.QUERY+"\n"+reply_review.format_question("Выбор? | Первый | Второй")+"\nВыбери кнопкой."
        self.store.finish_job(job["id"],body,job["lease_generation"],{42})
        bot=telegram.TelegramBot(self.bot.s,self.store)
        bot._api=Mock()
        bot.deliver_one()
        keys=json.loads(bot._api.call_args.args[1]["reply_markup"])["inline_keyboard"][0]
        self.assertEqual(len(keys),3)
        for k in keys:
            bot._handle({"callback_query":{"id":"a","from":{"id":42},"data":k["callback_data"],
                "message":{"chat":{"type":"private","id":42}}}})
        self.assertEqual(self.store.db.execute("SELECT value FROM settings WHERE key GLOB 'reply-choice:*'").fetchall()[0][0],"a")
        self.assertFalse(director_pr.write_allowed(self.store,42))
