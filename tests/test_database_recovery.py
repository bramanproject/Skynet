import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from skynet_runtime.store import Store, SCHEMA_VERSION
from skynet_runtime.backup import restore_to_new_file


class DatabaseRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "skynet.sqlite3"
        self.now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)

    def tearDown(self):
        self.tmp.cleanup()

    def test_backup_and_restore_committed_wal_data(self):
        store = Store(self.path)
        try:
            job_id = store.enqueue("owner_prompt", {"text":"persistent data","telegram_user_id":123,"telegram_chat_id":123})
            job = store.next_job()
            store.finish_job(job_id, "saved result", job["lease_generation"], {123})
            store.record_telegram_update("bot", 42, True)
            snapshot = store.create_backup(self.now)
            self.assertEqual(snapshot.stat().st_mode & 0o777, 0o600)
            self.assertEqual(store.create_backup(self.now), snapshot)
            store.enqueue("owner_prompt", {"text":"after snapshot"})
            recovered_path = self.root / "recovered.sqlite3"
            restore_to_new_file(snapshot, recovered_path)
            recovered = Store(recovered_path)
            try:
                self.assertEqual(recovered.get_owner_job(job_id,123)["result"],"saved result")
                self.assertEqual(recovered.telegram_offset("bot"),43)
                self.assertEqual(recovered.status()["notifications"]["pending"],1)
                self.assertEqual(recovered.status()["jobs"],{"done":1})
                self.assertEqual(recovered.db.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            finally:
                recovered.close()
        finally:
            store.close()

    def legacy(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',created_at TEXT NOT NULL,started_at TEXT,finished_at TEXT,result TEXT,error TEXT)")
            db.execute("INSERT INTO jobs(kind,payload,created_at) VALUES('fetch_url','{}','2026-12-18')")

    def test_migration_creates_prechange_snapshot(self):
        self.legacy()
        with self.assertLogs("skynet", level="INFO") as messages:
            store = Store(self.path)
        self.assertIn("Verified pre-migration SQLite backup at schema 0", messages.output[0])
        try:
            self.assertEqual(store.db.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(store.status()["jobs"],{"queued":1})
            pre = list((self.root/"backups").glob("skynet-pre-v1-*.sqlite3"))
            self.assertEqual(len(pre),1)
            with sqlite3.connect(pre[0]) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],0)
                self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0],1)
                self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='notification_outbox'").fetchone())
        finally:
            store.close()

    def test_failed_migration_rolls_back_ddl_and_keeps_original(self):
        self.legacy()
        original = Store._migrate_v1
        def fail_after_ddl(instance):
            original(instance)
            raise RuntimeError("injected migration failure")
        with patch.object(Store, "_migrate_v1", fail_after_ddl):
            with self.assertRaisesRegex(RuntimeError,"injected"):
                Store(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0],1)
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='notification_outbox'").fetchone())
        self.assertEqual(len(list((self.root/"backups").glob("skynet-pre-v1-*.sqlite3"))),1)

    def test_refuses_newer_schema(self):
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA user_version=999")
        with self.assertRaisesRegex(RuntimeError,"newer"):
            Store(self.path)

    def test_daily_retention_and_no_overwrite_restore(self):
        store = Store(self.path)
        try:
            for day in range(5):
                latest = store.create_backup(self.now+timedelta(days=day))
            self.assertEqual(len(list((self.root/"backups").glob("skynet-????-??-??.sqlite3"))),3)
            with self.assertRaises(FileExistsError):
                restore_to_new_file(latest,self.path)
            self.assertTrue(self.path.exists())
        finally:
            store.close()

    def test_backup_budget_and_symlink_fail_closed(self):
        store = Store(self.path)
        try:
            with patch("skynet_runtime.backup.MAX_SNAPSHOT_BYTES",1):
                with self.assertRaisesRegex(RuntimeError,"storage safety"):
                    store.create_backup(self.now)
            self.assertEqual(list((self.root/"backups").iterdir()),[])
            (self.root/"backups").rmdir()
            other = self.root/"other"
            other.mkdir()
            (self.root/"backups").symlink_to(other,target_is_directory=True)
            with self.assertRaisesRegex(RuntimeError,"symlink"):
                store.create_backup(self.now)
            self.assertEqual(list(other.iterdir()),[])
        finally:
            store.close()
