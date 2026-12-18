import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

URL = "https://www.fl.ru/projects/5532501/demo.html"


class NoticeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"bot.db"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.bot = TelegramBot(SimpleNamespace(telegram_bot_token="dummy", telegram_allowed_user_ids={7,8}), self.store)
        self.bot.send = Mock()

    def handle(self, text, owner=7, **extra):
        self.bot._handle({"message":dict(text=text, message_id=1, chat={"id":owner, "type":"private"},
                                         **{"from":{"id":owner}}, **extra)})

    def test_forward_is_data_even_with_command(self):
        self.handle("/pause", forward_origin={})
        self.handle("/run private " + URL, forward_origin={})
        self.assertFalse(self.store.is_paused())
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.store.recent_notices(7),[dict(url=URL,status="unverified")])
        self.assertNotIn("private", str(tuple(self.store.db.execute("SELECT * FROM owner_notices").fetchone())))

    def test_entities_and_caption(self):
        self.handle("", caption="Проект", caption_entities=[{"type":"text_link","url":URL}], forward_origin={})
        self.handle("/inbox")
        self.assertIn(URL, self.bot.send.call_args.args[1])

    def test_dedup_across_restart_and_no_reopen(self):
        self.handle("/lead "+URL)
        self.handle("Заказ закрыт "+URL, forward_origin={})
        self.handle("/lead "+URL.replace("demo","another"))
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.recent_notices(7),[dict(url=URL,status="closed")])

    def test_only_owner_sees_notices(self):
        self.handle("/lead "+URL, owner=9)
        self.assertFalse(self.store.recent_notices(9))
        self.handle("/lead "+URL)
        self.handle("/inbox",owner=8)
        self.assertNotIn(URL,self.bot.send.call_args.args[1])

    def test_ambiguous_or_secret_links(self):
        for link in [URL+"?token=x", URL.replace("fl.ru","fl.ru.example"), URL+" "+URL.replace("5532501","999")]:
            self.handle("/lead "+link)
        self.assertFalse(self.store.recent_notices(7))

    def test_expiration_and_capacity(self):
        with patch.object(self.store,"now",return_value="2026-12-01T01:00:00+00:00"):
            for i in range(1,103):
                self.handle("/lead "+URL.replace("5532501", str(i)))
            self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM owner_notices").fetchone()[0],100)
        with patch.object(self.store,"now",return_value="2026-12-08T01:00:00+00:00"):
            self.assertFalse(self.store.recent_notices(7))
