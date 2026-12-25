import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pilots.claude_review import MODEL, RailwayReviewer, examine, request


class Claude(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = sqlite3.connect(Path(folder.name)/"exam.db")
        self.addCleanup(self.db.close)
        self.sha = "a"*40
        self.sent = []
        self.record = None
        self.adapter = RailwayReviewer("agent", self.sent.append, lambda uid:self.record)
        self.assertFalse(self.check()[1])
        self.packet = self.sent[0]["data"]
        self.assertEqual(request(self.packet), self.sent[0])
        text = json.dumps(dict(id=self.packet["id"], results={
            k:dict(verdict="pass" if "phase" in v else "fail",
                   reason="Review requires a positive integer", example="Reject minus one")
            for k,v in self.packet["artifacts"].items()}))
        self.run_record = dict(id="r",automationId="agent",status="COMPLETED",cloudAgentId="c",
                               cloudAgentTaskId="t",sessionId="s",resultText=text,
                               snapshot=dict(railwayAccess="NONE",data=self.packet))
        self.task = dict(taskId="t",cloudAgentId="c",sessionId="s",model=MODEL,text=text,
                         status="completed",metadata=dict(automationId="agent",automationRunId="r"))
        self.record = ("r", self.packet, self.run_record, self.task)

    def check(self):
        return examine(self.db, self.sha, lambda:self.sha, self.adapter.send, lookup=self.adapter.lookup)

    def test_reconcile_once(self):
        self.assertTrue(self.check()[1])
        self.assertTrue(self.check()[1])
        self.assertEqual(len(self.sent),1)
        with self.assertRaises(ValueError):
            examine(self.db, self.sha, lambda:"b"*40, self.adapter.send)

    def test_wrong_identity_run_or_content(self):
        for field in ("model","sessionId","taskId","text","status","cloudAgentId"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.record = ("r", self.packet, self.run_record, {**self.task,field:"different"})
                self.check()
        self.assertEqual(len(self.sent),1)

    def test_extra_permissions_and_wrong_payload(self):
        for changes in (dict(railwayAccess="FULL"),dict(data={})):
            with self.assertRaises(ValueError):
                self.run_record["snapshot"] = dict(railwayAccess="NONE", data=self.packet) | changes
                self.check()
