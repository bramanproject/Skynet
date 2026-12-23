import tempfile
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
from skynet_runtime import plan_checks as checks
from skynet_runtime.store import Store


class LocalActions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"working.db"
        self.store=Store(self.path)
        self.addCleanup(lambda:self.store.close())
        self.store.create_backup()
        self.first=dict(id="restore",source="chat",priority="direct",status="planned",operation="restore-check",title="Копия")
        self.next=dict(self.first,id="sources",title="Снимки",after="restore",operation="sources-check")
        self.plan=dict(tasks=[self.first,self.next])
        self.send=Mock()
        self.action=Mock(return_value="снимки проверены")
        for c in (patch.object(checks.owner_plan,"enabled",return_value=False),
                  patch.object(checks.owner_plan,"current",return_value=self.plan),
                  patch.dict(checks.ACTIONS,{"sources-check":self.action})):
            c.start()
            self.addCleanup(c.stop)

    def tick(self):
        checks.tick(self.store,None,self.send)

    def test_verify_restore_then_next_action_and_no_repeat(self):
        self.tick()
        self.assertIn("восстановлена",self.send.call_args.args[0]["body"])
        self.action.assert_not_called()
        self.assertFalse(list((self.path.parent/"backups").glob(".restore-check-*")))
        self.store.close()
        self.store=Store(self.path)
        self.tick()
        self.tick()
        self.assertEqual(self.send.call_count,2)
        self.action.assert_called_once()

    def test_restart_after_lost_ack_replays_result_not_action(self):
        self.send.side_effect=TimeoutError
        self.tick()
        pending=self.send.call_args.args[0]
        self.store.close()
        self.store=Store(self.path)
        self.send.side_effect=None
        with patch.dict(checks.ACTIONS,{"restore-check":Mock(side_effect=AssertionError)}):
            self.tick()
        self.assertEqual(pending,self.send.call_args.args[0])
        self.action.assert_not_called()
        self.tick()
        self.action.assert_called_once()

    def test_paused_blocked_untrusted_and_independent(self):
        self.first["status"]="blocked"
        self.plan["tasks"]+=[dict(self.first,id="independent",status="doing"),
                            dict(self.first,id="untrusted",source="site",priority="normal",status="doing")]
        self.store.set_paused(True)
        self.tick()
        self.send.assert_not_called()
        self.store.set_paused(False)
        self.tick()
        self.tick()
        self.send.assert_called_once()
        self.action.assert_not_called()

    def test_no_action_from_title_or_unknown_operation(self):
        self.first["operation"]="arbitrary"
        self.tick()
        self.send.assert_not_called()
