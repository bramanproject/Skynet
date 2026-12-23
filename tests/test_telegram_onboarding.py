import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class PrivatePanel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "test.db")
        self.addCleanup(self.store.close)

    def setup_bot(self, ids=""):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN":"dummy","TELEGRAM_ALLOWED_USER_IDS":ids}, clear=True):
            self.bot = TelegramBot(Settings.from_env(), self.store)
        self.bot.send = Mock()

    def message(self, text, uid=42, **extra):
        self.bot._handle({"message":{"message_id":1,"text":text,"chat":{"type":"private","id":uid},
                                     "from":{"id":uid,"is_bot":False},**extra}})

    def test_token_only_does_not_grant_access_to_first_caller(self):
        self.setup_bot()
        self.message("/start")
        self.assertIn("42", self.bot.send.call_args.args[1])
        self.message("/id",uid=92)
        self.assertIn("92", self.bot.send.call_args.args[1])
        for text in ("/panel","/pause","/company","/status","/finance RUB","/run test","/inbox","test"):
            self.message(text)
        self.assertEqual(self.bot.send.call_count,2)
        self.assertFalse(self.store.is_paused())
        self.assertFalse(self.bot.s.telegram_ready)
        self.assertIsNone(self.store.next_job())

    def test_disabled_onboarding_in_public_and_forwarded_messages(self):
        self.setup_bot()
        self.message("/id",forward_origin={})
        self.message("/id",chat={"type":"group","id":-42})
        self.message("/id",chat={"type":"private","id":77})
        self.message("/start",via_bot={})
        self.bot.send.assert_not_called()

    def test_explicit_owner_required_after_setup(self):
        self.setup_bot("42")
        for text in ("/start","/id","/pause","/status","/panel"):
            self.message(text,uid=17)
        self.bot.send.assert_not_called()
        self.assertFalse(self.store.is_paused())
        self.message("/start")
        self.assertIn("подтверждён",self.bot.send.call_args.args[1])
        self.message("/pause")
        self.message("статус")
        self.assertIn("паузе",self.bot.send.call_args.args[1])
        self.message("/resume")
        self.assertFalse(self.store.is_paused())

    def test_no_spurious_jobs_when_unfunded(self):
        self.setup_bot("42")
        for text in ("/run test","/opportunity https://example.org","Вопрос","/status","меню"):
            self.message(text)
            self.assertIn("ИИ выключен", self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())

    def test_channel_messages_do_not_reach_control(self):
        self.setup_bot("42")
        self.bot._handle({"channel_post":{"text":"/pause","message_id":1,"chat":{"id":-1}}})
        self.message("/pause",sender_chat={"id":-1})
        self.message("/pause",**{"from":{"id":42,"is_bot":True}})
        self.assertFalse(self.store.is_paused())
        self.bot.send.assert_not_called()

    def test_private_poll_uses_cursor_during_onboarding(self):
        self.setup_bot()
        self.bot._api = Mock(return_value=[{"update_id":55,"message":{"message_id":1,"text":"/id",
            "from":{"id":42},"chat":{"type":"private","id":42}}}])
        self.bot.poll_once()
        self.bot.poll_once()
        self.bot.send.assert_called_once()
        self.assertEqual(self.store.telegram_offset(self.bot.bot_key),56)

    def test_upgrade_from_live_v3_preserves_existing_data(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"upgrade.db"
            original = Store(path)
            original.set_paused(True)
            original.close()
            with sqlite3.connect(path) as db:
                db.execute("DROP TABLE owner_notices")
                db.execute("PRAGMA user_version=3")
            db.close()
            upgraded = Store(path)
            try:
                self.assertTrue(upgraded.is_paused())
                self.assertEqual(upgraded.recent_notices(42),[])
                backup, = (Path(root)/"backups").glob("skynet-pre-v4-*.sqlite3")
                with sqlite3.connect(backup) as db:
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],3)
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                db.close()
            finally:
                upgraded.close()

    def test_owner_shortcuts_match_read_only_commands(self):
        self.setup_bot("42")
        for phrase, command in [("Что с сервером?", "/status"), ("Что  в очереди?!", "/tasks"),
                                ("покажи заказы", "/inbox"), ("источники", "/sources"),
                                ("Сколько заработали?", "/finance RUB")]:
            self.message(command)
            expected = self.bot.send.call_args
            self.bot.send.reset_mock()
            self.message(phrase)
            self.assertEqual(self.bot.send.call_args, expected)
        self.assertIsNone(self.store.next_job())

    def test_shortcuts_do_not_grant_access_or_execute_actions(self):
        self.setup_bot("42")
        self.message("финансы", uid=17)
        self.message("заказы", chat={"type":"group","id":42})
        self.bot.send.assert_not_called()
        self.message("покажи заказы и /pause")
        self.assertIn("не сохранён", self.bot.send.call_args.args[1])
        self.assertFalse(self.store.is_paused())

    def test_company_report_and_margin(self):
        self.setup_bot("42")
        for phrase, expected in [("Как дела у компании?", "поступило"),
                                 ("Заказ 12000, комиссия 15%, расходы 3200", "7000.00"),
                                 ("заказ 10, комиссия 2,5%, расходы 20", "Убыток"),
                                 ("заказ 10, комиссия 200%, расходы 1", "Проверь")]:
            self.message(phrase)
            self.assertIn(expected, self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())

    @patch("skynet_runtime.channel.api")
    def test_no_channel_writes_from_panel(self, api):
        self.setup_bot("42")
        self.message("/post", uid=17)
        self.bot.send.assert_not_called()
        with patch.dict(os.environ, {}, clear=True):
            self.message("/channel")
            self.assertIn("не подключён", self.bot.send.call_args.args[1])
            self.message("/post margin")
            self.assertIn("7 000", self.bot.send.call_args.args[1])
            self.message("/post publish")
            self.message("/publish")
        api.assert_not_called()

    @patch("skynet_runtime.channel.api")
    def test_diary_previews(self, api):
        self.setup_bot("42")
        self.message("Дневник")
        self.assertIn("/post 7", self.bot.send.call_args.args[1])
        for i in range(1,8):
            self.message(f"/post {i}")
            text = self.bot.send.call_args.args[1]
            self.assertIn(f"{i}/7",text)
            self.assertLess(len(text),1800)
        api.assert_not_called()

    def test_funnel_replaces_and_sums(self):
        self.setup_bot("42")
        for body in ["/stats 5 12 1 1 0","/stats 5 120 5 3 1","/stats 7 80 2 1 0","/funnel"]:
            self.message(body)
        result = self.bot.send.call_args.args[1]
        self.assertIn("Всего · 200 / 7 / 4 / 1",result)
        self.assertIn("20.0",result)
        self.assertEqual(self.store.financial_summary("RUB")["confirmed_inflows_minor"],0)
        self.assertEqual(self.store.diary_counts(421),{})

    def test_funnel_rejects_invalid_input(self):
        self.setup_bot("42")
        for body in ["/stats 0 50 2 1 1","/stats 1 50 2 1 2","/stats 5 5 1 2 0",
                     "/stats 7 55 1 1 1 name","/stats 5 30 1 1 -1"]:
            self.message(body)
        self.message("/stats 5 30 1 1 1",uid=17)
        self.message("/stats 5 30 1 1 1",forward_origin={})
        self.assertEqual(self.store.diary_counts(42),{})
        self.assertEqual(self.store.diary_counts(17),{})

    @patch("skynet_runtime.channel.api")
    def test_replies_are_private_templates(self, api):
        self.setup_bot("42")
        for word in ["ОБРАЗЕЦ", "ПРОВЕРКА"]:
            self.message("/reply " + word)
            self.assertIn("не отправлен", self.bot.send.call_args.args[1])
            self.assertIn("строк", self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        api.assert_not_called()

    @patch("skynet_runtime.channel.api")
    def test_editor_only(self, api):
        self.setup_bot("42")
        for command in ["каналы", "тренды", "/post meme"]:
            self.message(command, uid=17)
        self.bot.send.assert_not_called()
        for command, snippet in [("каналы", "DNative"), ("тренды", "RSS"), ("/post meme", "6–7")]:
            self.message(command)
            self.assertIn(snippet,self.bot.send.call_args.args[1])
        api.assert_not_called()
        self.assertIsNone(self.store.next_job())

    @patch("skynet_runtime.channel.api")
    def test_ops_is_private_read_only(self, api):
        self.setup_bot("42")
        self.message("/ops",uid=90)
        self.message("Все направления",chat={"type":"group","id":42})
        self.bot.send.assert_not_called()
        with patch.dict(os.environ,{},clear=True):
            self.message("Отчёт по всем направлениям!")
        report = self.bot.send.call_args.args[1]
        for phrase in ("Gemini не подключён","публикация не настроена","замеров нет",
                       "только локальные правила","настроено 0","Выпусков в серии 7"):
            self.assertIn(phrase,report)
        self.assertLess(len(report),1800)
        self.assertIsNone(self.store.next_job())
        api.assert_not_called()

    def test_ops_isolates_metrics_and_does_not_disclose_config(self):
        self.setup_bot("42")
        self.store.set_diary_counts(42,1,[10,5,2,1])
        self.store.set_diary_counts(420,1,[100,22,20,12])
        with patch.dict(os.environ,{"SKYNET_PUBLISHER_TOKEN":"private-secret","SKYNET_CHANNEL_ID":"-10077777777"}):
            self.message("Что сейчас работает?")
        report = self.bot.send.call_args.args[1]
        self.assertIn("обращений 5, целевых 2, оплативших 1",report)
        self.assertNotIn("private-secret",report)
        self.assertNotIn("-10077777777",report)
        self.assertIn("права проверь",report)
