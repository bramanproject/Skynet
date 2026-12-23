import json
import unittest
from unittest.mock import patch, Mock

import test_direct_chat
from pilots.drift_detector import inspect_markers
from skynet_runtime import direct_chat, owner_plan, telegram
from skynet_runtime.sync_review import report, HELP


class Precision(unittest.TestCase):
    def test_integer_clocks_distinguish_all_observable_cases(self):
        for rate in (120,240):
            ambiguous=detected=0
            for n in range(9,31):
                for sign in (-1,1):
                    times=[100*i+4000*(i>=n//2) for i in range(n)]
                    ramp=[t+sign*1000*t/times[-1]/rate for t in times]
                    step=[t+sign*1000*(i>=n//2)/rate for i,t in enumerate(times)]
                    r,s=([round(v) for v in group] for group in (ramp,step))
                    slow=inspect_markers(times,r,rate)
                    cut=inspect_markers(times,s,rate)
                    self.assertFalse(cut["progressive"])
                    if r==s:
                        self.assertTrue(slow["needs_precision"])
                        self.assertIsNone(slow["progressive"])
                        self.assertIsNone(slow["drift_frames"])
                        self.assertIn("точные",report(f"/sync {rate}\n"+" ".join(map(str,times))+"\n"+" ".join(map(str,r))))
                        ambiguous+=1
                    else:
                        self.assertTrue(slow["progressive"])
                        self.assertGreater(sign*slow["drift_frames"],.5)
                        detected+=1
                    self.assertTrue(inspect_markers(times,ramp,rate)["progressive"])
                    self.assertFalse(inspect_markers(times,step,rate)["progressive"])
            self.assertEqual((detected,ambiguous),(44,0) if rate==120 else (30,14))

    def test_reject_malformed_without_reflection(self):
        for text in ("/sync", "/sync 25\n1 2\n3 4", "/sync 25\nuser-input\n4", "/sync nan\n1\n2",
                     "/sync 0\n"+"1 "*20+"\n"+"1 "*20, "/sync "+"0"*4500):
            self.assertEqual(report(text),HELP)


class Owner(unittest.TestCase):
    setUp=test_direct_chat.Chat.setUp
    send=test_direct_chat.Chat.send

    def test_markers_are_private_local_and_do_not_create_model_jobs(self):
        text="\n".join(HELP.splitlines()[1:4])
        self.send(text,user=77)
        self.bot.send.assert_not_called()
        self.send(text)
        # The true 40 ms shift is inside both displayed uncertainty ranges.
        self.assertIn("0,94–1,06 кадра (37,61–42,40 мс)",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.conn.request.assert_not_called()

    def question(self,change):
        self.send("/ai on")
        self.send("Задача: Проверить код agent.py в GitHub",2)
        self.send("Обычно",3)
        job=self.store.next_job()
        data=dict(priorities={},tasks=[],reviews=[])
        with patch.object(owner_plan,"current",return_value=data),patch.object(
                direct_chat,"_dialogue",return_value="[OWNER_DECISION] Что проверить? | Очередь | Каналы"),patch(
                "skynet_runtime.owner_cycle.put",return_value=True):
            result=self.agent.run_job(job)
            self.assertNotIn("/approve",result)
            self.assertNotIn("Проверено на сервере",result)
            self.assertIn("А · Очередь",result)
            self.assertTrue(self.store.finish_job(job["id"],result,job["lease_generation"],{42}))
            if change:
                data["priorities"]["media"]="system"
            bot=telegram.TelegramBot(self.s,self.store)
            bot._api=Mock()
            bot.deliver_one()
            keys=json.loads(bot._api.call_args.args[1]["reply_markup"])["inline_keyboard"][0]
            return [k["text"] for k in keys]

    def test_technical_task_offers_buttons(self):
        self.assertEqual(self.question(False),["Вариант А","Вариант Б","Отложить"])

    def test_question_invalidated_before_delivery(self):
        self.assertEqual(self.question(True),["Сверить с планом","Отложить"])


class Contaminated(unittest.TestCase):
    def test_rounded_edit_with_one_displaced_marker(self):
        for rate in (120,240):
            for size in (11,17,23,29):
                for sign in (-1,1):
                    times=[100*i+4000*(i>=size//2) for i in range(size)]
                    for slide in (False,True):
                        y=[round(x+(1.25+sign*(x/times[-1] if slide else int(i>=size//2)))*1000/rate)
                           for i,x in enumerate(times)]
                        y[size//3]+=round(1000/rate)
                        r=inspect_markers(times,y,rate)
                        if r["progressive"] is None:
                            self.assertTrue(r["needs_precision"])
                        else:
                            self.assertEqual(r["progressive"],slide)
