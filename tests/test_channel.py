import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from skynet_runtime.channel import publish_once, verify


class ChannelTests(TestCase):
    def setUp(self):
        self.token = "123456:" + "x"*25
        self.target = "-100123456789"
        env = patch.dict(os.environ, SKYNET_PUBLISHER_TOKEN=self.token,
                         TELEGRAM_BOT_TOKEN="99999:dummy", SKYNET_CHANNEL_ID=self.target)
        env.start()
        self.addCleanup(env.stop)
        mock = patch("skynet_runtime.channel.api")
        self.api = mock.start()
        self.addCleanup(mock.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.checks = [dict(id=123456, is_bot=True),dict(type="channel",id=int(self.target)),
                       dict(user=dict(id=123456),status="administrator",can_post_messages=True)]

    def test_private_group_and_wrong_channel(self):
        for kind, number in [("private",int(self.target)),("group",int(self.target)),("channel",-1)]:
            self.api.side_effect = [self.checks[0],dict(type=kind,id=number)]
            with self.assertRaises(ValueError):
                publish_once("crm",self.directory)

    def test_distinct_bot(self):
        with self.assertRaises(ValueError):
            verify(self.token,self.target,"123456:other")
        self.api.assert_not_called()

    def test_missing_rights(self):
        self.checks[2]["can_post_messages"] = False
        self.api.side_effect = self.checks
        with self.assertRaises(ValueError):
            publish_once("crm",self.directory)

    def test_unknown_delivery_no_retry(self):
        self.api.side_effect = self.checks + [TimeoutError()] + self.checks
        with self.assertRaises(TimeoutError):
            publish_once("crm",self.directory)
        with self.assertRaises(FileExistsError):
            publish_once("crm",self.directory)
        self.assertEqual(sum(c.args[1]=="sendMessage" for c in self.api.call_args_list),1)

    def test_success_receipt(self):
        self.api.side_effect = self.checks + [dict(chat=self.checks[1],message_id=91)]
        self.assertEqual(publish_once("margin",self.directory),91)
        self.assertEqual(next(self.directory.iterdir()).read_text(),"pending\n91")

    def test_comment_request_requires_linked_group(self):
        for slug in ("3", "5", "7"):
            self.api.side_effect = self.checks
            with self.assertRaisesRegex(ValueError, "discussion"):
                publish_once(slug, self.directory)
        self.assertFalse(list(self.directory.iterdir()))
