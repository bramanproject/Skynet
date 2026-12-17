"""Small durable SQLite queue and event log for Skynet autonomy runtime."""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path

class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS tasks (
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, prompt TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued', result TEXT, error TEXT,
          created_at REAL NOT NULL, started_at REAL, finished_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, id);
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER, kind TEXT NOT NULL,
          payload TEXT NOT NULL, created_at REAL NOT NULL,
          FOREIGN KEY(task_id) REFERENCES tasks(id)
        );
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS model_usage (
          id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, model TEXT NOT NULL,
          input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, cost_usd REAL NOT NULL, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS schedules (
          name TEXT PRIMARY KEY, prompt TEXT NOT NULL, interval_seconds INTEGER NOT NULL,
          next_run REAL NOT NULL, enabled INTEGER NOT NULL DEFAULT 1
        );
        ''')

    def event(self, task_id, kind, payload):
        self.db.execute("INSERT INTO events(task_id,kind,payload,created_at) VALUES(?,?,?,?)",
                        (task_id, kind, json.dumps(payload, ensure_ascii=False), time.time()))

    def enqueue(self, title, prompt):
        cur = self.db.execute("INSERT INTO tasks(title,prompt,created_at) VALUES(?,?,?)",
                              (title[:200], prompt, time.time()))
        task_id = cur.lastrowid
        self.event(task_id, "queued", {"title": title})
        return task_id

    def claim(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT * FROM tasks WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            if row:
                self.db.execute("UPDATE tasks SET status='running',started_at=? WHERE id=?", (time.time(), row['id']))
                self.event(row['id'], "started", {})
            self.db.execute("COMMIT")
            return dict(row) if row else None
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def finish(self, task_id, result):
        self.db.execute("UPDATE tasks SET status='done',result=?,finished_at=? WHERE id=?",
                        (result, time.time(), task_id))
        self.event(task_id, "completed", {"result_chars": len(result)})

    def fail(self, task_id, error):
        self.db.execute("UPDATE tasks SET status='failed',error=?,finished_at=? WHERE id=?",
                        (error[:4000], time.time(), task_id))
        self.event(task_id, "failed", {"error": error[:1000]})

    def get_setting(self, key, default=None):
        row=self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row['value'] if row else default

    def set_setting(self, key, value):
        self.db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key,str(value)))

    def add_usage(self, provider, model, input_tokens, output_tokens, cost_usd):
        self.db.execute("INSERT INTO model_usage(provider,model,input_tokens,output_tokens,cost_usd,created_at) VALUES(?,?,?,?,?,?)",
                        (provider, model, int(input_tokens), int(output_tokens), float(cost_usd), time.time()))

    def spend_since(self, timestamp):
        row=self.db.execute("SELECT COALESCE(SUM(cost_usd),0) AS total FROM model_usage WHERE created_at>=?", (timestamp,)).fetchone()
        return float(row['total'])

    def list_tasks(self, limit=30):
        return [dict(r) for r in self.db.execute("SELECT id,title,status,result,error,created_at,started_at,finished_at FROM tasks ORDER BY id DESC LIMIT ?", (limit,))]

    def add_schedule(self, name, prompt, interval_seconds):
        self.db.execute("INSERT OR REPLACE INTO schedules(name,prompt,interval_seconds,next_run,enabled) VALUES(?,?,?,?,1)",
                        (name, prompt, interval_seconds, time.time()+interval_seconds))

    def due_schedules(self):
        now = time.time()
        rows = self.db.execute("SELECT * FROM schedules WHERE enabled=1 AND next_run<=?", (now,)).fetchall()
        for r in rows:
            self.enqueue(r['name'], r['prompt'])
            self.db.execute("UPDATE schedules SET next_run=? WHERE name=?", (now+r['interval_seconds'], r['name']))
        return len(rows)
