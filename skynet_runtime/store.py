import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._db_lock = threading.RLock()
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',created_at TEXT NOT NULL,started_at TEXT,finished_at TEXT,result TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,level TEXT NOT NULL,event TEXT NOT NULL,details TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY AUTOINCREMENT,provider TEXT NOT NULL,model TEXT NOT NULL,day TEXT NOT NULL,input_tokens INTEGER NOT NULL,output_tokens INTEGER NOT NULL,estimated_usd REAL NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS model_reservations(id INTEGER PRIMARY KEY AUTOINCREMENT,day TEXT NOT NULL,estimated_usd REAL NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status,id);
        CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day);
        CREATE INDEX IF NOT EXISTS idx_reservations_day ON model_reservations(day);
        """); self.db.commit()

    @staticmethod
    def now(): return datetime.now(timezone.utc).isoformat()
    @staticmethod
    def today(): return datetime.now(timezone.utc).date().isoformat()
    def event(self, level, event, details=None):
        with self._db_lock:
            self.db.execute("INSERT INTO events(level,event,details,created_at) VALUES(?,?,?,?)",(level,event,json.dumps(details or {},ensure_ascii=False),self.now())); self.db.commit()
    def enqueue(self, kind, payload):
        with self._db_lock:
            cur=self.db.execute("INSERT INTO jobs(kind,payload,created_at) VALUES(?,?,?)",(kind,json.dumps(payload,ensure_ascii=False),self.now())); self.db.commit(); return cur.lastrowid
    def next_job(self, lease_hours=2):
        # Recover only tasks whose two-hour lease expired; active workers renew periodically.
        from datetime import timedelta
        now = datetime.now(timezone.utc); cutoff = (now - timedelta(hours=lease_hours)).isoformat(); started = now.isoformat()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self.db.execute("UPDATE jobs SET status='queued',started_at=NULL WHERE status='running' AND started_at IS NOT NULL AND started_at<?", (cutoff,))
                row = self.db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
                if row is None:
                    self.db.commit(); return None
                changed = self.db.execute("UPDATE jobs SET status='running',started_at=? WHERE id=? AND status='queued'", (started, row['id'])).rowcount
                if changed != 1:
                    self.db.rollback(); return None
                claimed = self.db.execute("SELECT * FROM jobs WHERE id=?", (row['id'],)).fetchone()
                self.db.commit(); return dict(claimed)
            except Exception:
                self.db.rollback(); raise
    def renew_job_lease(self, job_id):
        """Extend a running job's lease; return False if it is no longer owned."""
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE jobs SET started_at=? WHERE id=? AND status='running'",
                (self.now(), job_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def finish_job(self, job_id, result):
        with self._db_lock:
            self.db.execute("UPDATE jobs SET status='done',finished_at=?,result=? WHERE id=?",(self.now(),result,job_id)); self.db.commit()
    def fail_job(self, job_id, error):
        with self._db_lock:
            self.db.execute("UPDATE jobs SET status='failed',finished_at=?,error=? WHERE id=?",(self.now(),error[:2000],job_id)); self.db.commit()
    def reserve_usage(self, estimated_cost, max_calls, daily_budget):
        """Atomically reserve one API call and its conservative estimated cost."""
        day=self.today()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                usage=self.db.execute("SELECT COUNT(*) calls,COALESCE(SUM(estimated_usd),0) cost FROM usage WHERE day=?",(day,)).fetchone()
                reserved=self.db.execute("SELECT COUNT(*) calls,COALESCE(SUM(estimated_usd),0) cost FROM model_reservations WHERE day=?",(day,)).fetchone()
                if max_calls <= 0 or int(usage['calls'])+int(reserved['calls']) >= max_calls:
                    self.db.rollback(); return None
                if daily_budget <= 0 or float(usage['cost'])+float(reserved['cost'])+estimated_cost > daily_budget:
                    self.db.rollback(); return None
                cur=self.db.execute("INSERT INTO model_reservations(day,estimated_usd,created_at) VALUES(?,?,?)",(day,estimated_cost,self.now()))
                self.db.commit(); return cur.lastrowid
            except Exception:
                self.db.rollback(); raise
    def complete_usage_reservation(self, reservation_id, model, input_tokens, output_tokens, cost):
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row=self.db.execute("SELECT day FROM model_reservations WHERE id=?",(reservation_id,)).fetchone()
                if row is None: raise RuntimeError("Model usage reservation was lost.")
                self.db.execute("INSERT INTO usage(provider,model,day,input_tokens,output_tokens,estimated_usd,created_at) VALUES(?,?,?,?,?,?,?)",("openai-compatible",model,row['day'],input_tokens,output_tokens,cost,self.now()))
                self.db.execute("DELETE FROM model_reservations WHERE id=?",(reservation_id,))
                self.db.commit()
            except Exception:
                self.db.rollback(); raise
    def release_usage_reservation(self, reservation_id):
        with self._db_lock:
            self.db.execute("DELETE FROM model_reservations WHERE id=?",(reservation_id,)); self.db.commit()
    def add_usage(self, model, input_tokens, output_tokens, cost):
        day=self.today()
        with self._db_lock:
            self.db.execute("INSERT INTO usage(provider,model,day,input_tokens,output_tokens,estimated_usd,created_at) VALUES(?,?,?,?,?,?,?)",("openai-compatible",model,day,input_tokens,output_tokens,cost,self.now())); self.db.commit()
    def usage_today(self):
        day=self.today()
        with self._db_lock:
            row=self.db.execute("SELECT COUNT(*) calls,COALESCE(SUM(estimated_usd),0) cost FROM usage WHERE day=?",(day,)).fetchone()
            return int(row['calls']),float(row['cost'])
    def status(self):
        with self._db_lock:
            jobs={r['status']:r['n'] for r in self.db.execute("SELECT status,COUNT(*) n FROM jobs GROUP BY status")}; calls,cost=self.usage_today(); p=self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone(); last=self.db.execute("SELECT created_at,event,level FROM events ORDER BY id DESC LIMIT 1").fetchone()
            return {"jobs":jobs,"calls_today":calls,"estimated_cost_today_usd":round(cost,6),"paused":bool(p and p['value']=='1'),"last_event":dict(last) if last else None}
    def is_paused(self):
        with self._db_lock:
            row=self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone(); return bool(row and row['value']=='1')
    def set_paused(self, paused):
        with self._db_lock:
            self.db.execute("INSERT INTO settings(key,value) VALUES('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if paused else '0',)); self.db.commit()
    def close(self): self.db.close()
