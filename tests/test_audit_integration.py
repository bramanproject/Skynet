from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

import test_director_core
from pilots import reconcile_exports as engine
from skynet_runtime import source_audit, project_memory
from skynet_runtime.store import Store


class Repair(TestCase):
    def test_learn_multiplier_on_right_and_reject_bad_patch(self):
        base = (("k;net\nX;1.25", "n;p;id\n1;1.25;X", ()),
                ("k;net\nZ;0", "n;p;id\n1;4.50;Z", (((1,), (1,), ("total",)),)))
        failure = ("k;net\nA;6.30", "n;p;id\n3;2.10;A", ())
        independent = ("net;k\n0,30;B", "id;p;n\nB;0.10;3", ())
        before = engine.learn(base)
        self.assertNotEqual(before(*failure[:2]), ())
        after = engine.repair(base, failure, independent)
        self.assertEqual(after(*independent[:2]), ())
        self.assertEqual(after("k;net\nC;9", "n;p;id\n4;2.25;C"), ())
        self.assertEqual(before(*failure[:2]), (((1,), (1,), ("total",)),))
        for bad in (failure, (*independent[:2], (((1,), (1,), ("total",)),))):
            with self.assertRaises(ValueError):
                engine.repair(base, failure, bad)
        with self.assertRaises(ValueError):
            engine.repair(base, independent, ("k;net\nZ;1", "n;p;id\n1;2;Z", ()))

    def test_no_guessing_or_failed_regressions(self):
        base = (("k;p;n;m\nA;1.10;1;1", "id;sum\nA;1.10", ()),
                ("k;p;n;m\nA;2.10;1;1", "id;sum\nA;2", (((1,), (1,), ("total",)),)))
        failure = ("k;p;n;m\nA;1.10;2;2", "id;sum\nA;2.20", ())
        independent = ("k;p;n;m\nB;1.20;3;1", "id;sum\nB;3.60", ())
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            engine.repair(base, failure, independent)
        # A multiplier that would break an originally passing case cannot be promoted.
        first = (base[0][0].replace(";1;1", ";2;1"), *base[0][1:])
        with self.assertRaises(ValueError):
            engine.repair((first,base[1]), (failure[0][:-1]+"1", *failure[1:]), independent)


class Commands(TestCase):
    setUp = test_director_core.DirectorCore.setUp
    send = test_director_core.DirectorCore.send

    def test_learned_comparison_private_bounded_and_no_side_effects(self):
        cmd = "/compare\nкод;цена;штук\nPRIVATE;0.10;3\nX;2;1\n---\nкод;итог\nPRIVATE;0.30\nY;1"
        self.assertFalse(self.send(cmd, owner=77))
        result = self.send(cmd)
        self.assertNotIn("PRIVATE", result)
        self.assertNotIn("разные итоги",result)
        self.assertIn("нет справа",result)
        self.assertIn("нет слева",result)
        self.assertIn("разные итоги",self.send(cmd.replace("0.30","0.29")))
        for invalid in ("0", "1.1", "1000000", "=1+2", "-1"):
            self.assertIn("отклонена", self.send(cmd.replace(";3\n", ";"+invalid+"\n")))
        self.assertIn("отклонена",self.send(cmd.replace("PRIVATE;0.30","private;0.30")))
        self.assertIn("отклонена",self.send(cmd.replace("PRIVATE;0.30","PRIVATE;0.30 " + ";x")))
        self.assertIn("совпадают",self.send("/compare\nкод;сумма\n001;10\n---\nкод;итог\n001;10"))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_scoped_recall_and_deletion(self):
        self.send("/memory skynet решение Проверить резервную копию перед выпуском")
        self.send("/memory glasssound решение Проверить бэкап перед релизом")
        query = "/memory skynet найти сверка бэкапа"
        answer = self.send(query)
        self.assertIn("№1",answer)
        self.assertNotIn("перед выпуском",answer)
        self.assertIn("Telegram",answer)
        self.send("/memory skynet решение Проверить бэкап после релиза")
        self.assertNotIn("№1",self.send(query))
        self.send("/memory skynet убрать 4")
        self.assertIn("№1",self.send(query))
        self.send("/memory skynet убрать 1")
        self.assertNotIn("№",self.send(query))
        self.http.assert_not_called()

    def test_summary_after_restart_preserves_all_decisions_and_originals(self):
        for line in ("решение Сначала сверить", "результат Старый итог", "решение Выпуск отложен",
                     "гипотеза Уточнить формат", "результат Новый итог"):
            self.send("/memory skynet "+line)
        self.send("/memory glasssound решение Другая запись")
        before = project_memory.records(self.store,42,"skynet")
        summary = self.send("/memory skynet итог")
        for value in ("Сначала сверить","Выпуск отложен","Новый итог","Гипотеза","Ранее · №2"):
            self.assertIn(value,summary)
        for value in ("Старый итог","Другая запись"):
            self.assertNotIn(value,summary)
        self.store.close()
        db = Store(self.path)
        self.addCleanup(db.close)
        self.assertEqual(project_memory.digest(db,42,"skynet"),summary)
        self.assertEqual(project_memory.records(db,42,"skynet"),before)
        self.assertNotIn("Выпуск",project_memory.digest(db,43,"skynet"))
        self.http.assert_not_called()

    def test_history_retained_without_contents(self):
        day = 86400
        now = int(datetime.now(timezone.utc).timestamp())
        def collect(state):
            for i in [*range(11, 1, -1), 0]:
                at = now - day*i
                state.update(status="ok",attempt=at, success=at,signals=[],
                             stats=dict(read=2,fresh=2,losses=dict(region=2)))
                source_audit.record(state,at)
            return True
        self.store.update_market(collect,"fl")
        state = self.store.market_state("fl")
        self.assertEqual(len(state["project_days"]),6)
        self.assertNotIn("signals",str(state["project_days"]))
        with patch("skynet_runtime.market.enabled",return_value=("fl","contract")):
            result = self.send("/sources week")
        self.assertIn("регион 2",result)
        self.assertIn("нет наблюдения",result)
        self.assertNotIn("contract",result)
        self.http.assert_not_called()
