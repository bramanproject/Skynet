import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pilots.checkpoint_exam import examine
from pilots.dev_api import _merge, flash
from pilots.dev_integration import Snapshot, JOBS, REPO


class Adapters(unittest.TestCase):
    def setUp(self):
        self.packet = dict(id="c"*32, criterion="Check schema version",
                           artifacts={"a"*24: "predicate A", "b"*24: "predicate B"})
        self.reply = dict(id=self.packet["id"], results={
            k: dict(verdict="fail", reason="Incorrect numeric equality", example="True is accepted")
            for k in self.packet["artifacts"]})
        self.pr = dict(state="open", draft=False, mergeable=True, mergeable_state="clean",
                       base=dict(ref="dev", sha="d"*40, repo=dict(full_name=REPO,id=1501057229)),
                       head=dict(sha="e"*40, repo=dict(full_name=REPO,id=1501057229)))
        self.s = Snapshot(REPO,"dev","d"*40,"e"*40,12,20,"e"*40,JOBS,0,True)

    def test_malformed_incomplete_or_wrong_identity(self):
        for model, finish, content, reason in (
                ("unknown", "stop", "{}", "identity"),
                ("deepseek-flash", "length", "{}", "Incomplete"),
                ("deepseek-flash", "stop", json.dumps(self.reply)[:-1], "delimiter")):
            raw = json.dumps(dict(model=model, choices=[dict(finish_reason=finish,
                             message=dict(role="assistant",content=content))])).encode()
            with patch("pilots.dev_api._exchange",return_value=raw) as call:
                with self.assertRaisesRegex(ValueError,reason):
                    flash(self.packet,"test")
                self.assertEqual(call.call_count,1)

    def test_exact_review_accepted_and_replay_not_resent(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = sqlite3.connect(Path(root.name)/"review.db")
        self.addCleanup(db.close)
        def server(host, method, path, token, data):
            self.assertEqual(host,"api.deepseek.com")
            packet = json.loads(json.loads(data)["messages"][1]["content"])
            reply = dict(id=packet["id"],results={
                label: dict(verdict="pass" if "type" in expr else "fail",
                            reason="Check exact type",example="True compared to one")
                for label, expr in packet["artifacts"].items()})
            return json.dumps(dict(model="deepseek-flash", choices=[dict(finish_reason="stop",
                message=dict(role="assistant",content=json.dumps(reply)))])).encode()
        with patch("pilots.dev_api._exchange",side_effect=server) as call:
            for _ in range(2):
                self.assertTrue(examine(db,self.s.head,lambda:self.s.head,lambda p:flash(p,"test"))[1])
            self.assertEqual(call.call_count,1)
            with self.assertRaises(ValueError):
                examine(db,self.s.head,lambda:self.s.base,lambda p:flash(p,"test"))
            self.assertEqual(call.call_count,1)

    def test_expected_head_only(self):
        with patch("pilots.dev_api._exchange",side_effect=[json.dumps(self.pr).encode(),
                   json.dumps(dict(merged=True,sha="f"*40)).encode()]) as call:
            self.assertEqual(_merge(self.s,"test"),"f"*40)
            host, method, path, _, body = call.call_args.args
            self.assertEqual((host,method,path),("api.github.com","PUT",f"/repos/{REPO}/pulls/12/merge"))
            self.assertEqual(json.loads(body),dict(sha=self.s.head,merge_method="merge"))

    def test_retarget_blocks_write(self):
        self.pr["base"]["ref"]="main"
        with patch("pilots.dev_api._exchange",return_value=json.dumps(self.pr).encode()) as call:
            with self.assertRaises(ValueError):
                _merge(self.s,"test")
            self.assertEqual(call.call_count,1)

    def test_fork_with_matching_name_blocked(self):
        self.pr["head"]["repo"]["id"] = 1
        with patch("pilots.dev_api._exchange",return_value=json.dumps(self.pr).encode()) as call:
            with self.assertRaises(ValueError):
                _merge(self.s,"test")
            self.assertEqual(call.call_count,1)
