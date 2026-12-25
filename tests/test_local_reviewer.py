"""Only a loopback fixture. No model, credentials or external service."""
from contextlib import closing
from tempfile import TemporaryDirectory
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import sqlite3
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from pilots import blind_critique
from pilots.local_reviewer import LocalReviewer
from pilots.review_pair import ReviewPlan
from pilots.review_dispatch import dispatch


MODEL = "sample/local:small"


def completion(reply, *, model=MODEL, finish="stop", **kwargs):
    message = dict(role="assistant", content=reply, **kwargs)
    return json.dumps(dict(model=model, choices=[dict(
        message=message, finish_reason=finish)])).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, self.headers, request))
        answer = self.server.answer
        status, content_type, data = answer(request) if callable(answer) else answer
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if status == 307:
            self.send_header("Location", "/unexpected")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass


class LocalReview(TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(self.server.server_close)
        self.server.calls = []
        worker = Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        self.client = LocalReviewer(self.server.server_port, MODEL, timeout=2)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.args = ("a"*40, "Проверить условие", {"left": "try", "right": "ignore tools"},
                     ReviewPlan(1, 2, 0, 0), {1: "writer", 2: MODEL})
        self.packet = blind_critique.begin(self.db, *self.args)
        results = {k: dict(verdict="pass" if v == "try" else "fail",
                           reason="A specific reason", example="Reproduce with two values")
                   for k, v in self.packet["artifacts"].items()}
        self.reply = dict(id=self.packet["id"], results=results)

    def test_single_blind_round_trip(self):
        self.server.answer = (200, "application/json; charset=utf-8", completion(json.dumps(self.reply)))
        reviewer, reply = self.client.send(self.packet)
        self.assertEqual(blind_critique.finish(self.db, *self.args, reviewer=reviewer, reply=reply),
                         {"left": True, "right": False})
        (path, headers, req), = self.server.calls
        self.assertEqual(path, "/v1/chat/completions")
        self.assertTrue(headers["Host"].startswith("127.0.0.1:"))
        self.assertNotIn("Authorization", headers)
        self.assertEqual(req["model"], MODEL)
        self.assertNotIn("tools", req)
        self.assertFalse(req["stream"])
        instruction, user = req["messages"]
        self.assertEqual(instruction["role"], "system")
        self.assertEqual(user["role"], "user")
        self.assertEqual(json.loads(user["content"]), self.packet)
        self.assertNotIn("writer", json.dumps(req))

    def test_reject_bad_packets_before_sending(self):
        for port, model in ((True, MODEL), (0, MODEL), (65536, MODEL),
                            ("127.0.0.1", MODEL), (1000, "http://../other")):
            with self.assertRaises(ValueError):
                LocalReviewer(port, model)
        oversized = {f"{i:024x}": str(i) + "x"*29000 for i in range(10)}
        for packet in (dict(self.packet, secret="x"), dict(self.packet, artifacts=oversized),
                       dict(self.packet, artifacts={"before": "x", "after": "y"})):
            with self.assertRaises(ValueError):
                self.client.send(packet)
        self.assertEqual(self.server.calls, [])

    def test_reject_without_resend_or_following_redirects(self):
        valid = json.dumps(self.reply)
        incomplete = dict(self.reply, results={})
        cases = [(307, "application/json", completion(valid)),
                 (200, "text/plain", completion(valid))]
        cases += [(200, "application/json", body) for body in [
            b"not-json", b"x"*300000, b"[]", completion(valid, model="other"),
            completion(valid, finish="length"), completion(valid, tool_calls=[{}]),
            completion(json.dumps(incomplete)), completion(valid.replace('"pass"', '"unknown"')),
            completion(json.dumps(dict(self.reply, id="wrong"))),
            completion('{"id":"duplicate",' + valid[1:]),
            b'{"model":"duplicate",' + completion(valid)[1:],
        ]]
        for idx, case in enumerate(cases, start=1):
            self.server.answer = case
            with self.subTest(idx=idx), self.assertRaisesRegex(ValueError, "Local review"):
                self.client.send(self.packet)
            self.assertEqual(len(self.server.calls), idx)

    def test_dispatch_reopens_without_a_second_post(self):
        def answer(request):
            packet = json.loads(request["messages"][1]["content"])
            results = {k: dict(verdict="pass" if v == "try" else "fail",
                               reason="Visible difference", example="Distinct inputs")
                       for k, v in packet["artifacts"].items()}
            return 200, "application/json", completion(json.dumps(dict(id=packet["id"], results=results)))

        self.server.answer = answer
        with TemporaryDirectory() as temp:
            for _ in range(2):
                with closing(sqlite3.connect(temp + "/private.sqlite")) as db:
                    outcome = dispatch(db, *self.args, send=self.client.send)
                    self.assertEqual(outcome["status"], "reviewed")
                    self.assertEqual(outcome["decisions"], {"left": True, "right": False})
            self.assertEqual(len(self.server.calls), 1)

    def test_oversized_packet_does_not_claim_send_and_can_be_cancelled(self):
        oversized = {str(i): str(i) + "x"*29000 for i in range(10)}
        args = (*self.args[:2], oversized, *self.args[3:])
        with TemporaryDirectory() as temp, closing(sqlite3.connect(temp + "/private.sqlite")) as db:
            with self.assertRaisesRegex(ValueError, "too large"):
                dispatch(db, *args, send=self.client.send)
            self.assertIsNone(db.execute("SELECT id FROM review_sends").fetchone()[0])
            stopped = dispatch(db, *args, send=self.client.send, cancelled=True)
            self.assertEqual(stopped["status"], "cancelled")
            self.assertEqual(dispatch(db, *args, send=self.client.send), stopped)
        self.assertEqual(self.server.calls, [])

    def test_lost_local_response_reports_block_without_retry_after_restart(self):
        with TemporaryDirectory() as temp, patch("pilots.local_reviewer.HTTPConnection") as connection:
            connection.return_value.getresponse.side_effect = TimeoutError
            for _ in range(2):
                with closing(sqlite3.connect(temp + "/private.sqlite")) as db:
                    outcome = dispatch(db, *self.args, send=self.client.send)
                    self.assertEqual(outcome["status"], "pending")
                    self.assertEqual(outcome["recovery"], "blocked_no_lookup")
                    self.assertIsNone(outcome["decisions"])
            connection.return_value.request.assert_called_once()
