"""Synthetic CRM projects only. No messages or money leave this process."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pilots.order_desk import OrderDesk
from pilots.offer_delivery import Brief, snapshot
from pilots.project_files import ProjectFiles
from test_checklist_export import _READY

A, B = "a" * 64, "b" * 64
ONE, TWO = "1" * 64, "2" * 64


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "desk.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.desk = OrderDesk(self.db)
        self.desk.open(A, "east", ONE, price=35020, revisions=1, hours=12)
        self.desk.open(B, "west", TWO, price=35020, revisions=1, hours=12)
        self.a = self.desk.client(ONE, A)
        self.b = self.desk.client(TWO, B)


class Rooms(Fixture):
    def test_two_projects_and_identical_request_ids(self):
        self.assertTrue(self.a.comment("msg1", "Сверьте 12 строк"))
        self.assertTrue(self.b.comment("msg1", "Запад"))
        self.assertTrue(self.desk.reply(A, "msg1", "Сверяем"))
        self.assertFalse(self.a.comment("msg1", "Сверьте 12 строк"))
        with self.assertRaises(ValueError):
            self.a.comment("msg1", "Замените текст")
        for who, key in ((TWO, A), (ONE, B), (ONE, "f" * 64), ("", A)):
            with self.assertRaises(PermissionError):
                self.desk.client(who, key)
        self.assertEqual(set(self.a.view()), {"price", "state", "version", "remaining", "history"})
        self.assertEqual([e["text"] for e in self.a.view()["history"]], ["Сверьте 12 строк", "Сверяем"])
        self.assertNotIn("Запад", str(self.a.view()))
        self.assertNotIn("Сверьте", str(self.b.view()))
        self.assertFalse(hasattr(self.a, "deliver"))
        self.assertFalse(hasattr(self.a, "reply"))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(OrderDesk(db).client(ONE, A).view(), self.a.view())

    def test_duplicate_scope_reassignment_and_bad_inputs(self):
        self.assertFalse(self.desk.open(A, "east", ONE, price=35020, revisions=1, hours=12))
        for key, project, who in ((A, "other", ONE), ("f"*64, "east", TWO), (A, "east", TWO)):
            with self.assertRaises(ValueError):
                self.desk.open(key, project, who, price=35020, revisions=1, hours=12)
        for text in ("", "   ", "\ud800", "x"*1001, False, {"state": "accepted"}, "a\0b"):
            with self.subTest(text=repr(text)[:16]), self.assertRaises(ValueError):
                self.a.comment("msg1", text)
        with self.assertRaises(ValueError):
            self.a.accept("ok", 1, "e"*64)
        self.assertEqual(self.a.view()["history"], ())

    def test_revocation_invalidates_old_views_and_survives_restart(self):
        self.a.comment("first", "Данные")
        self.assertTrue(self.desk.revoke(A))
        self.assertFalse(self.desk.revoke(A))
        for fn in (self.a.view, lambda: self.a.comment("first", "Данные"),
                   lambda: self.a.receive(1), lambda: self.desk.client(ONE, A)):
            with self.assertRaises(PermissionError):
                fn()
        self.assertEqual(self.b.view()["state"], "working")
        with closing(sqlite3.connect(self.path)) as db:
            with self.assertRaises(PermissionError):
                OrderDesk(db).client(ONE, A)

    def test_reject_busy_connection_and_leave_callers_transaction_intact(self):
        self.db.execute("CREATE TABLE elsewhere(n INTEGER)")
        self.db.execute("INSERT INTO elsewhere VALUES (1)")
        with self.assertRaises(ValueError):
            self.a.comment("first", "Не записывать")
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM elsewhere").fetchone()[0], 0)
        self.assertEqual(self.a.view()["history"], ())

    def test_concurrent_retries_have_one_winner(self):
        def post(_):
            with closing(sqlite3.connect(self.path)) as db:
                return OrderDesk(db).client(ONE, A).comment("repeat", "Один раз")
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(post, range(8))), 1)
        self.assertEqual(len(self.a.view()["history"]), 1)


@unittest.skipUnless(_READY, "Offline document tools unavailable")
class Handoff(Fixture):
    def setUp(self):
        super().setUp()
        self.grants = {("worker", p): {"read", "create"} for p in ("east","west")}
        self.fs = ProjectFiles(self.root, self.grants)
        for p in ("east","west"):
            (self.root / p).mkdir(mode=0o700)
        self.first, self.pin = self.source(1)

    def source(self, n, project="east", **change):
        quote = dict(currency="RUB", base=30000, rate=1255, records=4, total=35020,
                     hours=12, revisions=1, revision=n) | change
        brief = Brief(f"test{n}.csv", f"terms{n}.json", ("E", "M"), "E", "M",
                      40000, 72, 0, n)
        address = "a" if n == 1 else "e"
        data = f"E;M\na@example.test;3\nb@example.test;2\nc@example.test;2\n{address}@example.test;1"
        self.fs.create("worker", project, brief.table, data.encode())
        self.fs.create("worker", project, brief.quote, json.dumps(quote).encode())
        return brief, snapshot(self.fs, "worker", project, brief)

    def give(self, *pair, **kw):
        return self.desk.deliver(A, self.fs, "worker", *(pair or (self.first, self.pin)), **kw)

    def test_review_rework_accept_and_no_duplicate_delivery(self):
        one = self.give()
        self.assertTrue(one["created"])
        with closing(sqlite3.connect(self.path)) as db:
            retry = OrderDesk(db).deliver(A, self.fs, "worker", self.first, self.pin)
            self.assertEqual(retry, one | {"created": False})
        original = self.a.receive(1)
        self.assertEqual(sha256(original).hexdigest(), one["digest"])
        with self.assertRaises(ValueError):
            self.b.receive(1)
        with self.assertRaises(ValueError):
            self.a.accept("a1", 1, "0"*64)
        second, pin = self.source(2)
        with self.assertRaises(ValueError):
            self.give(second, pin)
        self.assertTrue(self.a.revise("r1", 1, one["digest"], "Проверьте исправленную таблицу"))
        self.assertFalse(self.a.revise("r1", 1, one["digest"], "Проверьте исправленную таблицу"))
        with self.assertRaises(ValueError):
            self.a.accept("r1", 1, one["digest"])
        two = self.give(second, pin)
        self.assertNotEqual(one["digest"], two["digest"])
        self.assertEqual(self.a.receive(1), original)
        with ZipFile(BytesIO(self.a.receive(2))) as z:
            self.assertEqual(z.read("checks.csv"), b"record;checks\n1;ok\n2;ok\n3;ok\n4;ok\n")
        with self.assertRaises(ValueError):
            self.a.accept("ok", 1, one["digest"])
        with self.assertRaises(ValueError):
            self.a.revise("r2", 2, two["digest"], "Ещё раз")
        self.assertTrue(self.a.accept("ok", 2, two["digest"]))
        self.assertFalse(self.a.accept("ok", 2, two["digest"]))
        self.assertEqual(self.a.view()["state"], "accepted")
        self.assertEqual([x["kind"] for x in self.a.view()["history"]],
                         ["delivery","revise","delivery","accept"])
        self.assertEqual(self.desk.accepted_price(A), 35020)
        with self.assertRaises(ValueError):
            self.desk.accepted_price(B)

    def test_foreign_pin_bad_digest_and_interrupted_work_leave_no_handoff(self):
        foreign, pin = self.source(1, "west")
        with self.assertRaises(ValueError):
            self.give(foreign, pin)
        with self.assertRaises(CancelledError):
            self.give(cancelled=lambda: True)
        read = self.fs.read
        def damaged(actor, project, name):
            data = read(actor, project, name)
            return data[:-1] if name.endswith(".zip") else data
        with patch.object(self.fs, "read", side_effect=damaged), self.assertRaises(ValueError):
            self.give()
        self.assertEqual(self.a.view()["state"], "working")
        self.assertEqual(self.a.view()["history"], ())
        self.assertTrue(self.give()["created"])

    def test_duplicate_delivery_still_requires_unchanged_access_and_inputs(self):
        self.give()
        with self.assertRaises(PermissionError):
            self.desk.deliver(A, self.fs, "other", self.first, self.pin)
        with self.assertRaises(ValueError):
            self.give(replace(self.first, max_hours=24), self.pin)
        with self.assertRaises(CancelledError):
            self.give(cancelled=lambda: True)
        self.fs.replace_grants({})
        with self.assertRaises(PermissionError):
            self.give()
        self.assertEqual(len(self.a.view()["history"]), 1)

    def test_revoked_between_verification_and_database_commit(self):
        from pilots.offer_delivery import prepare
        def interrupted(*args, **kwargs):
            result = prepare(*args, **kwargs)
            self.fs.replace_grants({})
            return result
        with patch("pilots.order_desk.prepare", side_effect=interrupted), self.assertRaises(PermissionError):
            self.give()
        self.assertEqual(self.a.view()["history"], ())

    def test_cancel_order_access_during_render(self):
        from pilots.offer_delivery import prepare
        def revoke_now(*args, **kwargs):
            result = prepare(*args, **kwargs)
            self.desk.revoke(A)
            return result
        with patch("pilots.order_desk.prepare", side_effect=revoke_now), self.assertRaises(PermissionError):
            self.give()
        with self.assertRaises(PermissionError):
            self.a.view()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM desk_files").fetchone()[0], 0)

    def test_corrupt_staged_bytes_block_read_and_accept(self):
        result = self.give()
        with self.db:
            self.db.execute("UPDATE desk_files SET payload=?", (b"bad archive",))
        with self.assertRaises(ValueError):
            self.a.receive(1)
        with self.assertRaises(ValueError):
            self.a.accept("request", 1, result["digest"])
        self.assertEqual(self.a.view()["state"], "review")

    def test_changed_price_or_terms_rejected_before_review(self):
        self.desk.open("c"*64, "new", ONE, price=35020, revisions=1, hours=12)
        (self.root / "new").mkdir(mode=0o700)
        self.fs = self.fs.replace_grants({**self.grants, ("worker", "new"): {"create", "read"}})
        bad = self.source(1, "new", hours=13)
        with self.assertRaises(ValueError):
            self.desk.deliver("c"*64, self.fs, "worker", *bad)
        self.assertEqual(self.desk.client(ONE, "c"*64).view()["history"], ())

    def test_end_to_end_two_versions_and_one_payment(self):
        from pilots.order_example import example
        page, data, totals = example()
        self.assertEqual(totals, dict(price=120000, received=120000, refunded=10000, fee=3500,
                                      cost=40000, proceeds=110000, net=66500, events=4))
        self.assertEqual(page.count("<li>"), 8)
        self.assertIn("Все 12 записей", page)
        self.assertIn("1 200,00 ₽", page)
        for internal in ("66500", "665,00", "пример.рф", "example.test", "receipt", "owner", A, ONE):
            self.assertNotIn(internal, page)
        with ZipFile(BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.namelist(), ["checks.csv", "checklist.docx",
                                           "checklist.pdf", "offer.pdf"])

    def test_only_one_concurrent_decision_can_win(self):
        result = self.give()
        def respond(action):
            with closing(sqlite3.connect(self.path)) as db:
                client = OrderDesk(db).client(ONE, A)
                try:
                    if action == "accept":
                        return client.accept("accept", 1, result["digest"])
                    return client.revise("revise", 1, result["digest"], "Исправить")
                except ValueError:
                    return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(respond, ("accept", "revise"))), 1)
        self.assertEqual(len(self.a.view()["history"]), 2)


    def test_cancel_between_render_and_commit_never_exposes_a_partial_delivery(self):
        from threading import Event
        stop = Event()
        def arriving(statement):
            if statement.startswith("BEGIN") and list((self.root/"east").glob("*.zip")):
                stop.set()
        self.db.set_trace_callback(arriving)
        try:
            with self.assertRaises(CancelledError):
                self.give(cancelled=stop.is_set)
        finally:
            self.db.set_trace_callback(None)
        self.assertTrue(stop.is_set())
        self.assertEqual(self.a.view()["history"], ())
        self.assertEqual(self.db.execute("SELECT count(*) FROM desk_files").fetchone()[0], 0)
        self.assertTrue(self.give()["created"])
        self.assertFalse(self.give()["created"])

    def test_rollback_if_grants_change_during_sql(self):
        def on_insert(statement):
            if statement.startswith("INSERT INTO desk_files"):
                self.fs.replace_grants({})
        self.db.set_trace_callback(on_insert)
        try:
            with self.assertRaises(PermissionError):
                self.give()
        finally:
            self.db.set_trace_callback(None)
        self.assertEqual(self.a.view()["state"], "working")
        self.assertEqual(self.a.view()["history"], ())


class History(Fixture):
    def test_new_messages_cannot_shift_older_pages_of_a_read(self):
        for i in range(400):
            self.a.comment(f"m{i}", f"entry {i}")
        first = self.a.view()["history"]
        self.desk.reply(A, "new", "Поздний ответ")
        older = self.a.view(1)["history"]
        self.assertEqual([row["text"] for row in older + first],
                         [f"entry {i}" for i in range(400)])
        self.assertEqual(self.a.view(2)["history"], ())
        self.assertEqual(self.a.view()["history"][-1]["text"], "Поздний ответ")


    def test_paginated_history_stays_inside_room(self):
        for i in range(202):
            self.a.comment(f"m{i}", f"строка {i}")
        self.b.comment("m1", "запад")
        self.assertEqual(len(self.a.view()["history"]), 200)
        self.assertEqual([r["text"] for r in self.a.view(1)["history"]], ["строка 0", "строка 1"])
        self.assertEqual(self.b.view(1)["history"], ())
        self.assertNotIn("запад", self.a.page(1))
        self.assertIn("строка 201", self.a.page())
        for bad in (-1, 1.2, True, "1"):
            with self.assertRaises(ValueError):
                self.b.view(bad)

    def test_disallow_shared_database(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE unrelated (value)")
            with self.assertRaises(ValueError):
                OrderDesk(db)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("unrelated",)])
