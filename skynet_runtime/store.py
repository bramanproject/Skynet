import json
import logging
import math
from . import spend_guard
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .backup import snapshot, verify_database

SCHEMA_VERSION = 4


class Store:
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self.path.exists() and self.path.stat().st_size > 0
        self.db = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._db_lock = threading.RLock()
        self.job_ready = threading.Condition()
        self.job_epoch = 0
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA foreign_keys=ON")
        try:
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Database schema is newer than this runtime")
            verify_database(self.db)
            if version < SCHEMA_VERSION:
                if existing:
                    snapshot(self.db, self.path, pre_migration=version+1)
                    logging.getLogger("skynet").info("Verified pre-migration SQLite backup at schema %d", version)
                self.db.execute("BEGIN IMMEDIATE")
                # Recheck after acquiring the write lock.
                current = self.db.execute("PRAGMA user_version").fetchone()[0]
                if current > SCHEMA_VERSION:
                    raise RuntimeError("Database schema is newer than this runtime")
                if current < 1:
                    self._migrate_v1()
                    self.db.execute("PRAGMA user_version=1")
                if current < 2:
                    self._migrate_v2()
                    self.db.execute("PRAGMA user_version=2")
                if current < 3:
                    self.db.execute("""CREATE TABLE evidence_submissions(
                        text_sha256 TEXT PRIMARY KEY, day TEXT NOT NULL,
                        job_id INTEGER NOT NULL REFERENCES jobs(id), url TEXT NOT NULL,
                        final_url TEXT NOT NULL, fetched_at TEXT NOT NULL, raw_sha256 TEXT NOT NULL)""")
                    self.db.execute("CREATE INDEX idx_evidence_day ON evidence_submissions(day)")
                    self.db.execute("PRAGMA user_version=3")
                if current < 4:
                    self.db.execute("""CREATE TABLE owner_notices(
                        owner INTEGER NOT NULL, number TEXT NOT NULL, url TEXT NOT NULL,
                        status TEXT NOT NULL, received TEXT NOT NULL, PRIMARY KEY(owner,number))""")
                    self.db.execute("PRAGMA user_version=4")
                verify_database(self.db)
                self.db.commit()
        except Exception:
            self.db.rollback()
            self.db.close()
            raise

    def _migrate_v1(self):
        schema_sql = """
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',created_at TEXT NOT NULL,started_at TEXT,finished_at TEXT,result TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS company_workstreams(
            workstream_id TEXT PRIMARY KEY, portfolio TEXT NOT NULL CHECK(portfolio IN ('commercial','technology','core')),
            department TEXT NOT NULL, title TEXT NOT NULL, objective TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','paused','completed')),
            priority INTEGER NOT NULL DEFAULT 100, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_workstreams_portfolio_status ON company_workstreams(portfolio,status,priority);
        CREATE TABLE IF NOT EXISTS investment_proposals(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, hypothesis TEXT NOT NULL,
            baseline TEXT NOT NULL, alternatives TEXT NOT NULL, one_time_cost_minor INTEGER NOT NULL,
            recurring_cost_minor INTEGER NOT NULL, currency TEXT NOT NULL, success_criteria TEXT NOT NULL,
            stop_conditions TEXT NOT NULL, deadline TEXT, status TEXT NOT NULL DEFAULT 'proposed'
            CHECK(status IN ('proposed','approved','rejected','deferred','experimenting','completed','stopped')),
            owner_decision TEXT, decided_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_investment_proposals_status ON investment_proposals(status,id);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,level TEXT NOT NULL,event TEXT NOT NULL,details TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY AUTOINCREMENT,provider TEXT NOT NULL,model TEXT NOT NULL,day TEXT NOT NULL,input_tokens INTEGER NOT NULL,output_tokens INTEGER NOT NULL,estimated_usd REAL NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS model_reservations(id INTEGER PRIMARY KEY AUTOINCREMENT,day TEXT NOT NULL,estimated_usd REAL NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS telegram_cursors(
            bot_key TEXT PRIMARY KEY, next_offset INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL, failed_update INTEGER, failures INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS notification_outbox(
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER NOT NULL REFERENCES jobs(id),
            recipient INTEGER NOT NULL, part INTEGER NOT NULL, message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','sent','dead_letter')),
            attempts INTEGER NOT NULL DEFAULT 0, available_at TEXT NOT NULL, lease_until TEXT,
            error TEXT, UNIQUE(job_id,recipient,part)
        );
        CREATE INDEX IF NOT EXISTS idx_outbox_pending ON notification_outbox(status,available_at,id);
        CREATE TABLE IF NOT EXISTS capabilities(
            capability_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            version TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('proposed','sandboxed','reviewed','approved','active','deprecated','disabled')),
            permissions TEXT NOT NULL, dependencies TEXT NOT NULL, docs_url TEXT, test_evidence TEXT,
            last_verified_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS capability_proposals(
            id INTEGER PRIMARY KEY AUTOINCREMENT, capability_id TEXT NOT NULL, title TEXT NOT NULL,
            problem TEXT NOT NULL, source_refs TEXT NOT NULL, recurrence_count INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'proposed', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_capability_proposals_status ON capability_proposals(status,id);
        CREATE TABLE IF NOT EXISTS knowledge_items(
            knowledge_key TEXT PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
            content TEXT NOT NULL, source_refs TEXT NOT NULL, confidence REAL NOT NULL,
            expires_at TEXT, last_used_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_expiry ON knowledge_items(expires_at);
        CREATE TABLE IF NOT EXISTS human_handoffs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER NOT NULL,
            owner_telegram_user_id INTEGER NOT NULL, provider TEXT NOT NULL,
            safe_origin TEXT NOT NULL, challenge_type TEXT, status TEXT NOT NULL
                CHECK(status IN ('pending','owner_reported','verified','expired','cancelled')),
            expires_at TEXT NOT NULL, verification_evidence_ref TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, verified_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_human_handoffs_owner_status
            ON human_handoffs(owner_telegram_user_id,status,id);
        CREATE TABLE IF NOT EXISTS financial_entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            direction TEXT NOT NULL CHECK(direction IN ('inflow','outflow')),
            amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
            currency TEXT NOT NULL CHECK(length(currency)=3),
            category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','voided')),
            occurred_at TEXT NOT NULL,
            source TEXT NOT NULL,
            external_ref TEXT,
            evidence_ref TEXT,
            notes TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_financial_entries_status_currency
            ON financial_entries(status,currency,occurred_at);
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status,id);
        CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day);
        CREATE INDEX IF NOT EXISTS idx_reservations_day ON model_reservations(day);
        """
        for statement in schema_sql.split(";"):
            if statement.strip():
                self.db.execute(statement)
        job_columns = {row["name"] for row in self.db.execute("PRAGMA table_info(jobs)").fetchall()}
        for column, declaration in (
            ("lane", "TEXT NOT NULL DEFAULT 'operations'"),
            ("priority", "INTEGER NOT NULL DEFAULT 100"),
            ("workstream_id", "TEXT"),
            ("idempotency_key", "TEXT"),
            ("owner_telegram_user_id", "INTEGER"),
            ("lease_generation", "INTEGER NOT NULL DEFAULT 0"),
            ("max_attempts", "INTEGER NOT NULL DEFAULT 1"),
            ("next_attempt_at", "TEXT"),
        ):
            if column not in job_columns:
                self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} {declaration}")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_idempotency ON jobs(idempotency_key) WHERE idempotency_key IS NOT NULL")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_lane_queue ON jobs(status,lane,priority,id)")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_owner_status ON jobs(owner_telegram_user_id,status,id)")

    def _migrate_v2(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS research_sources(
            url TEXT PRIMARY KEY, host TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            registered_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            last_attempt_day TEXT, fetched_at TEXT, final_url TEXT, content_type TEXT,
            raw_sha256 TEXT, text_sha256 TEXT, evidence_text TEXT, changed_at TEXT,
            seen_count INTEGER NOT NULL DEFAULT 0)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS source_fetch_attempts(
            day TEXT NOT NULL, url TEXT NOT NULL REFERENCES research_sources(url),
            host TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'reserved'
                CHECK(status IN ('reserved','collected','failed')),
            PRIMARY KEY(day,url))""")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_source_attempt_host_day ON source_fetch_attempts(day,host)")

    def sync_research_sources(self, sources):
        """Trusted configuration only. Model output cannot authorize network access."""
        if len(sources)>5 or len({u for u,h in sources}) != len(sources):
            raise ValueError("Too many or duplicate configured sources")
        now = self.now()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                known = {r[0] for r in self.db.execute("SELECT url FROM research_sources")}
                if len(known | {u for u,h in sources}) > 30:
                    raise RuntimeError("Research source registry capacity reached")
                self.db.execute("UPDATE research_sources SET active=0 WHERE active=1")
                for url, host in sources:
                    self.db.execute("INSERT INTO research_sources(url,host,registered_at,updated_at) VALUES(?,?,?,?) "
                                    "ON CONFLICT(url) DO UPDATE SET host=excluded.host,active=1,updated_at=excluded.updated_at",
                                    (url,host,now,now))
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

    def reserve_source_fetch(self, url, host, scheduled_day=None):
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                day = self.today()
                if scheduled_day is not None and scheduled_day != day:
                    self.db.commit()
                    return None
                row = self.db.execute("SELECT active,host FROM research_sources WHERE url=?", (url,)).fetchone()
                if row is None or not row["active"] or row["host"] != host:
                    raise ValueError("Source is not approved in the active registry")
                self.db.execute("DELETE FROM source_fetch_attempts WHERE day<?", ((datetime.fromisoformat(day)-timedelta(days=30)).date().isoformat(),))
                existing = self.db.execute("SELECT COUNT(*) FROM source_fetch_attempts WHERE day=? AND url=?", (day,url)).fetchone()[0]
                total = self.db.execute("SELECT COUNT(*) FROM source_fetch_attempts WHERE day=?", (day,)).fetchone()[0]
                domain = self.db.execute("SELECT COUNT(*) FROM source_fetch_attempts WHERE day=? AND host=?", (day,host)).fetchone()[0]
                if existing or total>=5 or domain>=2:
                    self.db.commit()
                    return None
                self.db.execute("INSERT INTO source_fetch_attempts(day,url,host) VALUES(?,?,?)", (day,url,host))
                self.db.execute("UPDATE research_sources SET last_attempt_day=? WHERE url=?", (day,url))
                self.db.commit()
                return day
            except Exception:
                self.db.rollback()
                raise

    def settle_source_fetch(self, url, day, evidence=None):
        now = self.now()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute("SELECT active,text_sha256,changed_at,last_attempt_day FROM research_sources WHERE url=?", (url,)).fetchone()
                success = (evidence is not None and row is not None and row["active"]
                           and row["last_attempt_day"] == day and self.today() == day)
                cur = self.db.execute("UPDATE source_fetch_attempts SET status=? WHERE day=? AND url=? AND status='reserved'",
                                      ("collected" if success else "failed",day,url))
                if cur.rowcount != 1:
                    self.db.commit()
                    return False
                if success:
                    changed = row["text_sha256"] != evidence["text_sha256"]
                    self.db.execute("UPDATE research_sources SET fetched_at=?,final_url=?,content_type=?,raw_sha256=?,"
                                    "text_sha256=?,evidence_text=?,changed_at=?,seen_count=seen_count+1 WHERE url=?",
                                    (now,evidence["final_url"],evidence["content_type"],evidence["raw_sha256"],
                                     evidence["text_sha256"],evidence["text"],now if changed else row["changed_at"],url))
                self.db.commit()
                return bool(success)
            except Exception:
                self.db.rollback()
                raise

    def sources_pending(self, job_ids):
        with self._db_lock:
            return any(self.db.execute(
                "SELECT 1 FROM jobs WHERE id=? AND kind='source_collect' AND status IN ('queued','running')",
                (job_id,)).fetchone() for job_id in job_ids)

    def save_notice(self, owner, number, url, status):
        now = self.now()
        cutoff = (datetime.fromisoformat(now) - timedelta(days=7)).isoformat()
        with self._db_lock, self.db:
            self.db.execute("DELETE FROM owner_notices WHERE received<=?", (cutoff,))
            # Replays cannot extend the retention window or reopen exclusions.
            self.db.execute("""INSERT INTO owner_notices VALUES(?,?,?,?,?)
                ON CONFLICT(owner,number) DO UPDATE SET status=excluded.status
                WHERE owner_notices.status='unverified' OR excluded.status IN ('assigned','closed')""",
                (owner, number, url, status, now))
            self.db.execute("""DELETE FROM owner_notices WHERE owner=? AND rowid IN
                (SELECT rowid FROM owner_notices WHERE owner=? ORDER BY received DESC,rowid DESC LIMIT -1 OFFSET 100)""",
                (owner, owner))
            return self.db.execute("SELECT status FROM owner_notices WHERE owner=? AND number=?",
                                   (owner, number)).fetchone()[0]

    def recent_notices(self, owner):
        cutoff = (datetime.fromisoformat(self.now()) - timedelta(days=7)).isoformat()
        with self._db_lock, self.db:
            self.db.execute("DELETE FROM owner_notices WHERE received<=?", (cutoff,))
            return [dict(r) for r in self.db.execute(
                "SELECT url,status FROM owner_notices WHERE owner=? ORDER BY received DESC,rowid DESC LIMIT 5",
                (owner,))]

    def feed_snapshot(self, url):
        with self._db_lock:
            return self.db.execute("""SELECT fetched_at,evidence_text FROM research_sources
                WHERE url=? AND active=1 AND final_url=url AND content_type='application/x-skynet-headlines'
                AND fetched_at IS NOT NULL""", (url,)).fetchone()

    def current_cards(self, day):
        """Current successful cache only, independent of model submission history."""
        with self._db_lock:
            return [dict(r) for r in self.db.execute("""
                SELECT s.url, s.evidence_text AS text FROM research_sources s
                JOIN source_fetch_attempts a ON s.url=a.url AND s.host=a.host
                WHERE s.active=1 AND s.url=s.final_url AND s.content_type='text/html'
                AND s.last_attempt_day=a.day AND a.day=? AND a.status='collected'
                AND substr(s.fetched_at,1,10)=a.day ORDER BY s.url LIMIT 5""", (day,))]

    def fresh_evidence(self, day):
        """Only completed, current-day, still active sources with unsubmitted text."""
        with self._db_lock:
            return [dict(row) for row in self.db.execute("""
                SELECT s.url, s.host, s.final_url, s.fetched_at, s.evidence_text, s.text_sha256, s.raw_sha256
                FROM research_sources s JOIN source_fetch_attempts a ON s.url=a.url AND s.host=a.host
                WHERE a.day=? AND a.status='collected' AND s.active=1 AND s.last_attempt_day=a.day AND s.content_type!='application/x-skynet-headlines'
                AND substr(s.fetched_at,1,10)=a.day AND NOT EXISTS (
                    SELECT 1 FROM evidence_submissions e WHERE e.text_sha256=s.text_sha256)
                ORDER BY s.url LIMIT 5""", (day,))]

    def claim_evidence(self, day, job, rows):
        """Commit the dispatch fence before network I/O. Never replay an uncertain call."""
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                current = self.db.execute(
                    "SELECT 1 FROM jobs WHERE id=? AND kind='evidence_digest' AND status='running' "
                    "AND lease_generation=? AND idempotency_key=?",
                    (job["id"], job["lease_generation"], "daily-research:" + day)).fetchone()
                if (not current or self.is_paused() or self.today() != day or not rows or
                        self.db.execute("SELECT 1 FROM evidence_submissions WHERE day=?", (day,)).fetchone()):
                    self.db.rollback()
                    return False
                fresh = self.fresh_evidence(day)
                if any(row not in fresh for row in rows):
                    self.db.rollback()
                    return False
                self.db.executemany("INSERT INTO evidence_submissions VALUES(?,?,?,?,?,?,?)", [
                    (r["text_sha256"], day, job["id"], r["url"], r["final_url"], r["fetched_at"],
                     r["raw_sha256"]) for r in rows])
                self.db.commit()
                return True
            except Exception:
                self.db.rollback()
                raise

    def release_unsent_evidence(self, job_id):
        with self._db_lock, self.db:
            self.db.execute("DELETE FROM evidence_submissions WHERE job_id=?", (job_id,))

    def source_report(self):
        with self._db_lock:
            day = self.today()
            stats = self.db.execute("""
                SELECT count(*) AS attempts, count(CASE WHEN status='collected' THEN 1 END) AS ok,
                       count(CASE WHEN status='failed' THEN 1 END) AS failed
                FROM source_fetch_attempts WHERE day=?""", (day,)).fetchone()
            active = self.research_source_summary()["active"]
            digest = self.db.execute("SELECT status FROM jobs WHERE kind='evidence_digest' AND idempotency_key=?",
                                     ("daily-research:" + day,)).fetchone()
            return {"day": day, "active": active, **dict(stats), "digest": digest[0] if digest else None}

    def research_source_summary(self):
        with self._db_lock:
            return dict(self.db.execute("SELECT count(*) AS registered,coalesce(sum(active),0) AS active,"
                                        "coalesce(sum(CASE WHEN fetched_at IS NOT NULL THEN 1 ELSE 0 END),0) AS collected "
                                        "FROM research_sources").fetchone())

    def trial_backup(self):
        from .backup import _copy_verified, _readonly
        with self._db_lock:
            daily = self.create_backup()
            target = daily.parent/"director-before-trial-v1.sqlite3"
            if target.is_symlink():
                raise RuntimeError("Unsafe backup target")
            if not target.exists():
                _copy_verified(self.db,target)
            check = _readonly(target)
            try:
                verify_database(check)
            finally:
                check.close()

    def trial_reserved(self):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key='director-budget:v1'").fetchone()
            return sum(json.loads(row[0])["used"].values()) if row else 0

    def create_backup(self, now=None):
        with self._db_lock:
            return snapshot(self.db, self.path, now=now)



    @staticmethod
    def _bounded_text(value, field, limit):
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must be a non-empty string of at most {limit} characters.")
        return value

    def register_capability(self, capability_id, name, description, version, status="proposed",
                            permissions=None, dependencies=None, docs_url=None, test_evidence=None,
                            last_verified_at=None):
        """Record a capability version; this never activates executable code."""
        capability_id = self._bounded_text(capability_id, "capability_id", 128)
        name = self._bounded_text(name, "name", 200)
        description = self._bounded_text(description, "description", 4000)
        version = self._bounded_text(version, "version", 64)
        allowed = {"proposed", "sandboxed", "reviewed", "approved", "active", "deprecated", "disabled"}
        if status not in allowed:
            raise ValueError("Unsupported capability lifecycle status.")
        permissions, dependencies = permissions or [], dependencies or []
        if not isinstance(permissions, list) or not all(isinstance(x, str) and len(x) <= 128 for x in permissions):
            raise ValueError("permissions must be a list of bounded strings.")
        if not isinstance(dependencies, list) or not all(isinstance(x, str) and len(x) <= 128 for x in dependencies):
            raise ValueError("dependencies must be a list of bounded strings.")
        if docs_url is not None:
            docs_url = self._bounded_text(docs_url, "docs_url", 2048)
        if test_evidence is not None:
            test_evidence = self._bounded_text(test_evidence, "test_evidence", 4000)
        now = self.now()
        with self._db_lock:
            self.db.execute("""
                INSERT INTO capabilities(capability_id,name,description,version,status,permissions,dependencies,docs_url,test_evidence,last_verified_at,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(capability_id) DO UPDATE SET name=excluded.name,description=excluded.description,
                    version=excluded.version,status=excluded.status,permissions=excluded.permissions,
                    dependencies=excluded.dependencies,docs_url=excluded.docs_url,test_evidence=excluded.test_evidence,
                    last_verified_at=excluded.last_verified_at,updated_at=excluded.updated_at
            """, (capability_id,name,description,version,status,json.dumps(permissions),json.dumps(dependencies),
                  docs_url,test_evidence,last_verified_at,now,now))
            self.db.commit()

    def find_capabilities(self, query, status=None, limit=50):
        query = self._bounded_text(query, "query", 200)
        limit = max(1, min(int(limit), 100))
        pattern = "%" + query.lower() + "%"
        sql = "SELECT * FROM capabilities WHERE (lower(capability_id) LIKE ? OR lower(name) LIKE ? OR lower(description) LIKE ?)"
        args = [pattern,pattern,pattern]
        if status is not None:
            if status not in {"proposed","sandboxed","reviewed","approved","active","deprecated","disabled"}:
                raise ValueError("Unsupported capability status.")
            sql += " AND status=?"; args.append(status)
        sql += " ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,name LIMIT ?"
        args.append(limit)
        with self._db_lock:
            return [dict(row) for row in self.db.execute(sql,args).fetchall()]

    def propose_capability(self, capability_id, title, problem, source_refs=None, recurrence_count=1):
        capability_id = self._bounded_text(capability_id, "capability_id", 128)
        title = self._bounded_text(title, "title", 200)
        problem = self._bounded_text(problem, "problem", 4000)
        if not isinstance(recurrence_count, int) or not 1 <= recurrence_count <= 1000000:
            raise ValueError("recurrence_count must be an integer from 1 to 1000000.")
        refs = source_refs or []
        if not isinstance(refs, list) or not all(isinstance(x, str) and len(x) <= 2048 for x in refs):
            raise ValueError("source_refs must be a list of bounded strings.")
        now = self.now()
        with self._db_lock:
            cur = self.db.execute("INSERT INTO capability_proposals(capability_id,title,problem,source_refs,recurrence_count,status,created_at,updated_at) VALUES(?,?,?,?,?,'proposed',?,?)",
                                  (capability_id,title,problem,json.dumps(refs),recurrence_count,now,now))
            self.db.commit()
            return cur.lastrowid

    def list_capability_proposals(self, status="proposed", limit=50):
        limit = max(1, min(int(limit), 100))
        with self._db_lock:
            rows = self.db.execute("SELECT * FROM capability_proposals WHERE status=? ORDER BY recurrence_count DESC,id LIMIT ?",(status,limit)).fetchall()
            return [dict(row) for row in rows]

    def record_knowledge(self, knowledge_key, title, category, content, source_refs=None, confidence=0.5, expires_at=None):
        knowledge_key = self._bounded_text(knowledge_key, "knowledge_key", 200)
        title = self._bounded_text(title, "title", 300)
        category = self._bounded_text(category, "category", 64)
        content = self._bounded_text(content, "content", 200000)
        if not isinstance(confidence, (int,float)) or not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1.")
        refs = source_refs or []
        if not isinstance(refs, list) or not all(isinstance(x, str) and len(x) <= 2048 for x in refs):
            raise ValueError("source_refs must be a list of bounded strings.")
        if expires_at is not None:
            expires_at = self._bounded_text(expires_at, "expires_at", 64)
        now = self.now()
        with self._db_lock:
            self.db.execute("""
                INSERT INTO knowledge_items(knowledge_key,title,category,content,source_refs,confidence,expires_at,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(knowledge_key) DO UPDATE SET title=excluded.title,category=excluded.category,
                    content=excluded.content,source_refs=excluded.source_refs,confidence=excluded.confidence,
                    expires_at=excluded.expires_at,updated_at=excluded.updated_at
            """,(knowledge_key,title,category,content,json.dumps(refs),float(confidence),expires_at,now,now))
            self.db.commit()

    def search_knowledge(self, query, include_expired=False, limit=50):
        query = self._bounded_text(query, "query", 200)
        limit = max(1, min(int(limit), 100))
        pattern = "%" + query.lower() + "%"
        sql = "SELECT * FROM knowledge_items WHERE (lower(knowledge_key) LIKE ? OR lower(title) LIKE ? OR lower(content) LIKE ?)"
        args = [pattern,pattern,pattern]
        if not include_expired:
            sql += " AND (expires_at IS NULL OR expires_at > ?)"; args.append(self.now())
        sql += " ORDER BY updated_at DESC LIMIT ?"; args.append(limit)
        with self._db_lock:
            return [dict(row) for row in self.db.execute(sql,args).fetchall()]

    def prune_expired_knowledge(self, now=None):
        now = now or self.now()
        with self._db_lock:
            cur = self.db.execute("DELETE FROM knowledge_items WHERE expires_at IS NOT NULL AND expires_at <= ?",(now,))
            self.db.commit()
            return cur.rowcount


    def create_human_handoff(self, job_id, owner_telegram_user_id, provider, url,
                             challenge_type=None, expires_at=None):
        """Persist a CAPTCHA/verification handoff without storing session secrets or page paths."""
        from urllib.parse import urlsplit
        if not isinstance(job_id, int) or job_id <= 0:
            raise ValueError("job_id must be a positive integer.")
        if not isinstance(owner_telegram_user_id, int) or owner_telegram_user_id <= 0:
            raise ValueError("owner_telegram_user_id must be a positive integer.")
        provider = self._bounded_text(provider, "provider", 200)
        parsed = urlsplit(url if isinstance(url, str) else "")
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("handoff URL must be an HTTPS URL without embedded credentials.")
        try:
            host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
            port = parsed.port
        except (UnicodeError, ValueError):
            raise ValueError("handoff URL has an invalid host or port.")
        if port not in (None, 443):
            raise ValueError("handoff URL must use the standard HTTPS port.")
        safe_origin = "https://" + host
        if expires_at is None:
            from datetime import timedelta
            expires_at = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        else:
            expires_at = self._bounded_text(expires_at, "expires_at", 64)
        try:
            parsed_expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("expires_at must be an ISO-8601 timestamp.")
        if parsed_expiry.tzinfo is None:
            raise ValueError("expires_at must include a timezone.")
        expires_at = parsed_expiry.astimezone(timezone.utc).isoformat()
        if challenge_type is not None:
            challenge_type = self._bounded_text(challenge_type, "challenge_type", 100)
        now = self.now()
        with self._db_lock:
            cur = self.db.execute(
                "INSERT INTO human_handoffs(job_id,owner_telegram_user_id,provider,safe_origin,challenge_type,status,expires_at,created_at,updated_at) VALUES(?,?,?,?,?,'pending',?,?,?)",
                (job_id, owner_telegram_user_id, provider, safe_origin, challenge_type, expires_at, now, now),
            )
            self.db.commit()
            return cur.lastrowid

    def get_human_handoff(self, handoff_id, owner_telegram_user_id):
        with self._db_lock:
            row = self.db.execute(
                "SELECT * FROM human_handoffs WHERE id=? AND owner_telegram_user_id=?",
                (handoff_id, owner_telegram_user_id),
            ).fetchone()
            return dict(row) if row else None

    def list_pending_human_handoffs(self, owner_telegram_user_id, limit=50):
        limit = max(1, min(int(limit), 100))
        with self._db_lock:
            rows = self.db.execute(
                "SELECT * FROM human_handoffs WHERE owner_telegram_user_id=? AND status IN ('pending','owner_reported') ORDER BY id DESC LIMIT ?",
                (owner_telegram_user_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def report_human_verification(self, handoff_id, owner_telegram_user_id):
        """Record the owner's report only; this does not prove verification or resume a job."""
        with self._db_lock:
            row = self.db.execute(
                "SELECT expires_at,status FROM human_handoffs WHERE id=? AND owner_telegram_user_id=?",
                (handoff_id, owner_telegram_user_id),
            ).fetchone()
            if row is None or row["status"] != "pending" or row["expires_at"] <= self.now():
                return False
            cur = self.db.execute(
                "UPDATE human_handoffs SET status='owner_reported',updated_at=? WHERE id=? AND status='pending'",
                (self.now(), handoff_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def confirm_human_verification(self, handoff_id, verification_evidence_ref):
        """Only a trusted provider adapter may confirm verification; owner report is insufficient."""
        evidence = self._bounded_text(verification_evidence_ref, "verification_evidence_ref", 512)
        now = self.now()
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE human_handoffs SET status='verified',verification_evidence_ref=?,verified_at=?,updated_at=? WHERE id=? AND status='owner_reported' AND expires_at>?",
                (evidence, now, now, handoff_id, now),
            )
            self.db.commit()
            return cur.rowcount == 1

    def expire_human_handoffs(self, now=None):
        now = now or self.now()
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE human_handoffs SET status='expired',updated_at=? WHERE status IN ('pending','owner_reported') AND expires_at<=?",
                (now, now),
            )
            self.db.commit()
            return cur.rowcount

    def record_financial_entry(self, direction, amount_minor, currency, category,
                               occurred_at, source, external_ref=None, notes=None):
        """Record a pending cash-ledger item. It is excluded from actuals until confirmed."""
        if direction not in {"inflow", "outflow"}:
            raise ValueError("direction must be inflow or outflow.")
        if not isinstance(amount_minor, int) or isinstance(amount_minor, bool) or amount_minor <= 0:
            raise ValueError("amount_minor must be a positive integer in the currency's minor unit.")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            raise ValueError("currency must be a three-letter ISO-style code.")
        currency = currency.upper()
        category = self._bounded_text(category, "category", 100)
        source = self._bounded_text(source, "source", 200)
        if external_ref is not None:
            external_ref = self._bounded_text(external_ref, "external_ref", 512)
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise ValueError("notes must be a string of at most 4000 characters.")
        if not isinstance(occurred_at, str) or len(occurred_at) > 64:
            raise ValueError("occurred_at must be a timezone-aware ISO-8601 timestamp.")
        try:
            parsed = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("occurred_at must be a timezone-aware ISO-8601 timestamp.")
        if parsed.tzinfo is None:
            raise ValueError("occurred_at must include a timezone.")
        occurred_at = parsed.astimezone(timezone.utc).isoformat()
        with self._db_lock:
            cur = self.db.execute(
                "INSERT INTO financial_entries(direction,amount_minor,currency,category,status,occurred_at,source,external_ref,notes,created_at) VALUES(?,?,?,?, 'pending',?,?,?,?,?)",
                (direction, amount_minor, currency, category, occurred_at, source, external_ref, notes, self.now()),
            )
            self.db.commit()
            return cur.lastrowid

    def confirm_financial_entry(self, entry_id, evidence_ref):
        """Promote a pending entry to a cash actual only with an evidence reference."""
        evidence_ref = self._bounded_text(evidence_ref, "evidence_ref", 512)
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE financial_entries SET status='confirmed',evidence_ref=? WHERE id=? AND status='pending'",
                (evidence_ref, entry_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def void_financial_entry(self, entry_id, reason):
        reason = self._bounded_text(reason, "reason", 1000)
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE financial_entries SET status='voided',notes=COALESCE(notes || char(10),'') || ? WHERE id=? AND status='pending'",
                (reason, entry_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def financial_summary(self, currency):
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
            raise ValueError("currency must be a three-letter code.")
        currency = currency.upper()
        with self._db_lock:
            row = self.db.execute(
                "SELECT COALESCE(SUM(CASE WHEN direction='inflow' THEN amount_minor ELSE 0 END),0) inflows_minor, "
                "COALESCE(SUM(CASE WHEN direction='outflow' THEN amount_minor ELSE 0 END),0) outflows_minor "
                "FROM financial_entries WHERE status='confirmed' AND currency=?",
                (currency,),
            ).fetchone()
            pending = self.db.execute(
                "SELECT COUNT(*) FROM financial_entries WHERE status='pending' AND currency=?",
                (currency,),
            ).fetchone()[0]
            return {
                "currency": currency,
                "confirmed_inflows_minor": int(row["inflows_minor"]),
                "confirmed_outflows_minor": int(row["outflows_minor"]),
                "net_cash_minor": int(row["inflows_minor"]) - int(row["outflows_minor"]),
                "pending_entries": int(pending),
                "basis": "confirmed_entries_only",
            }


    def create_workstream(self, workstream_id, portfolio, department, title, objective, priority=100):
        workstream_id = self._bounded_text(workstream_id, "workstream_id", 128)
        if portfolio not in {"commercial", "technology", "core"}:
            raise ValueError("portfolio must be commercial, technology or core.")
        department = self._bounded_text(department, "department", 120)
        title = self._bounded_text(title, "title", 200)
        objective = self._bounded_text(objective, "objective", 4000)
        if not isinstance(priority, int) or isinstance(priority, bool) or not 0 <= priority <= 1000:
            raise ValueError("priority must be an integer from 0 to 1000.")
        now = self.now()
        with self._db_lock:
            self.db.execute(
                "INSERT INTO company_workstreams(workstream_id,portfolio,department,title,objective,status,priority,created_at,updated_at) VALUES(?,?,?,?,?,'active',?,?,?) ON CONFLICT(workstream_id) DO UPDATE SET portfolio=excluded.portfolio,department=excluded.department,title=excluded.title,objective=excluded.objective,priority=excluded.priority,updated_at=excluded.updated_at",
                (workstream_id, portfolio, department, title, objective, priority, now, now))
            self.db.commit()
        return workstream_id

    def list_workstreams(self, portfolio=None, status=None, limit=100):
        if portfolio is not None and portfolio not in {"commercial", "technology", "core"}:
            raise ValueError("Unsupported portfolio.")
        if status is not None and status not in {"active", "paused", "completed"}:
            raise ValueError("Unsupported workstream status.")
        limit = max(1, min(int(limit), 200))
        sql = "SELECT * FROM company_workstreams WHERE 1=1"
        args = []
        if portfolio is not None:
            sql += " AND portfolio=?"; args.append(portfolio)
        if status is not None:
            sql += " AND status=?"; args.append(status)
        sql += " ORDER BY priority ASC,workstream_id LIMIT ?"; args.append(limit)
        with self._db_lock:
            return [dict(row) for row in self.db.execute(sql, args).fetchall()]

    def company_overview(self):
        """Read-only aggregate counters; no private task payloads or results."""
        with self._db_lock:
            streams = [dict(r) for r in self.db.execute(
                "SELECT portfolio,status,COUNT(*) AS count FROM company_workstreams GROUP BY portfolio,status ORDER BY portfolio,status"
            ).fetchall()]
            jobs = [dict(r) for r in self.db.execute(
                "SELECT lane,status,COUNT(*) AS count FROM jobs GROUP BY lane,status ORDER BY lane,status"
            ).fetchall()]
            proposals = [dict(r) for r in self.db.execute(
                "SELECT status,COUNT(*) AS count FROM investment_proposals GROUP BY status ORDER BY status"
            ).fetchall()]
        return {"workstreams": streams, "jobs": jobs, "investments": proposals}

    def set_workstream_status(self, workstream_id, status):
        if status not in {"active", "paused", "completed"}:
            raise ValueError("Unsupported workstream status.")
        with self._db_lock:
            cur = self.db.execute("UPDATE company_workstreams SET status=?,updated_at=? WHERE workstream_id=?",
                                  (status, self.now(), workstream_id))
            self.db.commit()
            return cur.rowcount == 1

    def create_investment_proposal(self, title, hypothesis, baseline, alternatives,
                                   one_time_cost_minor, recurring_cost_minor, currency,
                                   success_criteria, stop_conditions, deadline=None):
        title = self._bounded_text(title, "title", 200)
        hypothesis = self._bounded_text(hypothesis, "hypothesis", 4000)
        baseline = self._bounded_text(baseline, "baseline", 4000)
        success_criteria = self._bounded_text(success_criteria, "success_criteria", 4000)
        stop_conditions = self._bounded_text(stop_conditions, "stop_conditions", 4000)
        if not isinstance(alternatives, list) or not alternatives or len(alternatives) > 20 or not all(isinstance(x, str) and x.strip() and len(x) <= 1000 for x in alternatives):
            raise ValueError("alternatives must contain 1 to 20 bounded descriptions.")
        for value, name in ((one_time_cost_minor, "one_time_cost_minor"), (recurring_cost_minor, "recurring_cost_minor")):
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(name + " must be a non-negative integer.")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            raise ValueError("currency must be a three-letter ISO-style code.")
        currency = currency.upper()
        if deadline is not None:
            deadline = self._bounded_text(deadline, "deadline", 64)
            try:
                parsed = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
            except ValueError:
                raise ValueError("deadline must be timezone-aware ISO-8601.")
            if parsed.tzinfo is None:
                raise ValueError("deadline must include a timezone.")
            deadline = parsed.astimezone(timezone.utc).isoformat()
        now = self.now()
        with self._db_lock:
            cur = self.db.execute(
                "INSERT INTO investment_proposals(title,hypothesis,baseline,alternatives,one_time_cost_minor,recurring_cost_minor,currency,success_criteria,stop_conditions,deadline,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (title, hypothesis, baseline, json.dumps(alternatives, ensure_ascii=False), one_time_cost_minor,
                 recurring_cost_minor, currency, success_criteria, stop_conditions, deadline, now, now))
            self.db.commit()
            return cur.lastrowid

    def decide_investment_proposal(self, proposal_id, decision, owner_decision):
        if decision not in {"approved", "rejected", "deferred"}:
            raise ValueError("Owner decision must be approved, rejected or deferred.")
        owner_decision = self._bounded_text(owner_decision, "owner_decision", 2000)
        now = self.now()
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE investment_proposals SET status=?,owner_decision=?,decided_at=?,updated_at=? WHERE id=? AND status='proposed'",
                (decision, owner_decision, now, now, proposal_id))
            self.db.commit()
            return cur.rowcount == 1

    def list_investment_proposals(self, status=None, limit=50):
        allowed = {"proposed", "approved", "rejected", "deferred", "experimenting", "completed", "stopped"}
        if status is not None and status not in allowed:
            raise ValueError("Unsupported investment proposal status.")
        limit = max(1, min(int(limit), 100))
        sql = "SELECT * FROM investment_proposals"
        args = []
        if status is not None:
            sql += " WHERE status=?"; args.append(status)
        sql += " ORDER BY id DESC LIMIT ?"; args.append(limit)
        with self._db_lock:
            rows = [dict(row) for row in self.db.execute(sql, args).fetchall()]
        for row in rows:
            row["alternatives"] = json.loads(row["alternatives"])
        return rows

    @staticmethod
    def _job_lane(lane):
        if lane not in {"revenue", "delivery", "operations", "engineering", "research", "core"}:
            raise ValueError("Unsupported job lane.")
        return lane

    @staticmethod
    def now(): return datetime.now(timezone.utc).isoformat()
    @staticmethod
    def today(): return datetime.now(timezone.utc).date().isoformat()
    def event(self, level, event, details=None):
        with self._db_lock:
            self.db.execute("INSERT INTO events(level,event,details,created_at) VALUES(?,?,?,?)",(level,event,json.dumps(details or {},ensure_ascii=False),self.now())); self.db.commit()
    def wake_workers(self):
        with self.job_ready:
            self.job_epoch += 1
            self.job_ready.notify_all()

    def enqueue(self, kind, payload, lane="operations", priority=100, workstream_id=None, idempotency_key=None):
        lane = self._job_lane(lane)
        if not isinstance(priority, int) or isinstance(priority, bool) or not 0 <= priority <= 1000:
            raise ValueError("priority must be an integer from 0 to 1000.")
        if workstream_id is not None:
            workstream_id = self._bounded_text(workstream_id, "workstream_id", 128)
        if idempotency_key is not None:
            idempotency_key = self._bounded_text(idempotency_key, "idempotency_key", 200)
        owner_id = payload.get("telegram_user_id") if isinstance(payload, dict) else None
        if not isinstance(owner_id, int) or isinstance(owner_id, bool) or owner_id <= 0:
            owner_id = None
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if idempotency_key:
                    existing = self.db.execute("SELECT id FROM jobs WHERE idempotency_key=?", (idempotency_key,)).fetchone()
                    if existing:
                        self.db.commit()
                        return existing["id"]
                if workstream_id is not None and not self.db.execute(
                    "SELECT 1 FROM company_workstreams WHERE workstream_id=?", (workstream_id,)
                ).fetchone():
                    raise ValueError("Unknown workstream.")
                cur = self.db.execute(
                    "INSERT INTO jobs(kind,payload,created_at,lane,priority,workstream_id,idempotency_key,owner_telegram_user_id,max_attempts) VALUES(?,?,?,?,?,?,?,?,?)",
                    (kind, json.dumps(payload, ensure_ascii=False), self.now(), lane, priority, workstream_id, idempotency_key, owner_id, 3 if kind == "fetch_url" else 1))
                self.db.commit()
                self.wake_workers()
                return cur.lastrowid
            except Exception:
                self.db.rollback()
                raise

    def next_job(self, lease_hours=2, max_active=4, commercial_reserve=2,
                 lane_limits=None, owner_reserve=0, notification_owners=()):
        if not 0 <= owner_reserve <= max_active-commercial_reserve:
            raise ValueError("Invalid owner capacity reserve.")
        # Recover only tasks whose two-hour lease expired; active workers renew periodically.
        from datetime import timedelta
        now = datetime.now(timezone.utc); cutoff = (now - timedelta(hours=lease_hours)).isoformat(); started = now.isoformat()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                expired = self.db.execute("SELECT * FROM jobs WHERE status='running' AND started_at IS NOT NULL AND started_at<?", (cutoff,)).fetchall()
                for stale in expired:
                    # Only explicitly read-only fetch jobs may be replayed automatically.
                    # Paid model calls or unknown/future actions have ambiguous external outcomes.
                    if stale["kind"] == "fetch_url" and stale["lease_generation"] < stale["max_attempts"]:
                        retry_at = datetime.fromisoformat(stale["started_at"]) + timedelta(
                            hours=lease_hours, seconds=30 * 2 ** max(0, stale["lease_generation"] - 1))
                        self.db.execute("UPDATE jobs SET status='queued',started_at=NULL,next_attempt_at=? WHERE id=?",
                                        (retry_at.isoformat(), stale["id"]))
                    else:
                        self.db.execute("UPDATE jobs SET status='dead_letter',finished_at=?,error=? WHERE id=?",
                                        (started, "Lease expired; automatic retry unsafe or exhausted", stale["id"]))
                        self._queue_job_notifications(stale, "dead_letter", "", notification_owners, started)
                active_rows = self.db.execute("SELECT lane,COUNT(*) AS n FROM jobs WHERE status='running' GROUP BY lane").fetchall()
                active_by_lane = {r["lane"]: int(r["n"]) for r in active_rows}
                active_total = sum(active_by_lane.values())
                if active_total >= max_active:
                    self.db.commit()
                    return None
                limits = lane_limits or {"revenue":2,"delivery":2,"operations":1,"engineering":1,"research":1,"core":1}
                noncommercial_active = sum(n for lane,n in active_by_lane.items() if lane not in {"revenue","delivery"})
                commercial_active = sum(active_by_lane.get(lane, 0) for lane in ("revenue", "delivery"))
                owner_active = active_by_lane.get("core", 0)
                background_active = noncommercial_active - owner_active
                def capacity_available(lane):
                    if active_by_lane.get(lane, 0) >= limits.get(lane, 1):
                        return False
                    if owner_reserve:
                        # Explicit partitions: commercial, owner interaction, background.
                        if lane in {"revenue", "delivery"}:
                            return commercial_active < commercial_reserve
                        if lane == "core":
                            return owner_active < owner_reserve
                        return background_active < max_active-commercial_reserve-owner_reserve
                    return (lane in {"revenue", "delivery"}
                            or noncommercial_active < max(0, max_active-commercial_reserve))
                eligible = [lane for lane in ("revenue", "delivery", "operations", "engineering", "research", "core")
                            if capacity_available(lane)]
                if not eligible:
                    self.db.commit()
                    return None
                # Filter before ordering: a saturated lane or paused workstream cannot
                # hide eligible jobs behind an arbitrary candidate-window limit.
                marks = ",".join("?" for _ in eligible)
                row = self.db.execute(
                    "SELECT j.* FROM jobs j WHERE j.status='queued' AND (j.next_attempt_at IS NULL OR j.next_attempt_at<=?) AND j.lane IN (" + marks + ") "
                    "AND (j.workstream_id IS NULL OR EXISTS (SELECT 1 FROM company_workstreams w "
                    "WHERE w.workstream_id=j.workstream_id AND w.status='active')) "
                    "ORDER BY j.priority ASC,j.id ASC LIMIT 1", [started, *eligible]).fetchone()
                if row is None:
                    self.db.commit()
                    return None
                # Preserve the background and commercial partitions. Every fourth
                # personal slot is FIFO so a stream of urgent requests cannot bury work.
                if row["lane"]=="core" and owner_reserve:
                    phase = self.db.execute("SELECT value FROM settings WHERE key='core-phase:v1'").fetchone()
                    count = int(phase[0]) if phase else 0
                    if count==3:
                        row = self.db.execute(
                            "SELECT j.* FROM jobs j WHERE j.status='queued' AND j.lane='core' "
                            "AND (j.next_attempt_at IS NULL OR j.next_attempt_at<=?) "
                            "AND (j.workstream_id IS NULL OR EXISTS (SELECT 1 FROM company_workstreams w "
                            "WHERE w.workstream_id=j.workstream_id AND w.status='active')) "
                            "ORDER BY j.id LIMIT 1", (started,)).fetchone()
                    self.db.execute("INSERT OR REPLACE INTO settings VALUES('core-phase:v1',?)",(str((count+1)%4),))
                changed = self.db.execute("UPDATE jobs SET status='running',started_at=?,next_attempt_at=NULL,lease_generation=lease_generation+1 WHERE id=? AND status='queued'", (started, row['id'])).rowcount
                if changed != 1:
                    self.db.rollback(); return None
                claimed = self.db.execute("SELECT * FROM jobs WHERE id=?", (row['id'],)).fetchone()
                result = dict(claimed)
                result['payload'] = json.loads(result['payload'])
                self.db.commit(); return result
            except Exception:
                self.db.rollback(); raise
    def owner_progress(self, owner):
        if type(owner) is not int or owner <= 0:
            raise ValueError("Invalid owner.")
        with self._db_lock:
            rows = self.db.execute("""
                SELECT status, id, total FROM (
                    SELECT status, id, count(*) OVER (PARTITION BY status) AS total,
                           row_number() OVER (PARTITION BY status ORDER BY id DESC) AS rank
                    FROM jobs WHERE owner_telegram_user_id=? AND kind!='owner_brief'
                ) WHERE rank<=3 ORDER BY id DESC""", (owner,)).fetchall()
        groups = {}
        for row in rows:
            groups.setdefault(row["status"], (row["total"], []))[1].append(row["id"])
        return groups

    def list_owner_jobs(self, telegram_user_id, limit=30):
        if not isinstance(telegram_user_id, int) or isinstance(telegram_user_id, bool) or telegram_user_id <= 0:
            raise ValueError("telegram_user_id must be a positive integer.")
        limit = max(1, min(int(limit), 100))
        with self._db_lock:
            rows = self.db.execute(
                "SELECT id,kind,status,lane,priority,created_at,started_at,finished_at,result,error FROM jobs WHERE owner_telegram_user_id=? ORDER BY id DESC LIMIT ?",
                (telegram_user_id, limit),
            ).fetchall()
        owned = []
        for row in rows:
            item = dict(row)
            item["result"] = (item.get("result") or "")[:2000]
            item["error"] = (item.get("error") or "")[:1000]
            owned.append(item)
        return owned

    def recent_owner_dialogue(self, owner_id, before_job_id, limit=3, *, kind="owner_prompt"):
        """Only completed prior dialogue turns, scoped to a verified owner ID."""
        if type(owner_id) is not int or owner_id <= 0 or type(before_job_id) is not int or before_job_id <= 0:
            raise ValueError("Invalid dialogue scope.")
        limit = max(1, min(int(limit), 3))
        with self._db_lock:
            rows = self.db.execute(
                "SELECT payload,result FROM jobs WHERE owner_telegram_user_id=? AND kind=? "
                "AND status='done' AND id<? ORDER BY id DESC LIMIT ?",
                (owner_id, kind, before_job_id, limit)).fetchall()
        turns = []
        for row in reversed(rows):
            try:
                payload = json.loads(row["payload"])
                text = payload.get("text") if isinstance(payload, dict) else None
                if isinstance(text, str):
                    turns.append({"user": text[:600], "assistant": (row["result"] or "")[:800]})
            except (ValueError, TypeError):
                continue
        return turns

    def exam_job(self, owner):
        with self._db_lock:
            row = self.db.execute("SELECT id FROM jobs WHERE idempotency_key=? AND owner_telegram_user_id=?",
                                  ("cloud-orders-v1", owner)).fetchone()
            return row[0] if row else None

    def get_owner_job(self, job_id, telegram_user_id):
        if not isinstance(job_id, int) or isinstance(job_id, bool) or job_id <= 0:
            raise ValueError("job_id must be a positive integer.")
        if not isinstance(telegram_user_id, int) or isinstance(telegram_user_id, bool) or telegram_user_id <= 0:
            raise ValueError("telegram_user_id must be a positive integer.")
        with self._db_lock:
            row = self.db.execute(
                "SELECT id,kind,status,lane,result,error FROM jobs WHERE id=? AND owner_telegram_user_id=?",
                (job_id, telegram_user_id)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["result"] = (item["result"] or "")[:12000]
        item["error"] = (item["error"] or "")[:1000]
        return item

    def cancel_owner_job(self, job_id, telegram_user_id):
        if not isinstance(job_id, int) or isinstance(job_id, bool) or job_id <= 0:
            raise ValueError("job_id must be a positive integer.")
        if not isinstance(telegram_user_id, int) or isinstance(telegram_user_id, bool) or telegram_user_id <= 0:
            raise ValueError("telegram_user_id must be a positive integer.")
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute(
                    "SELECT status,owner_telegram_user_id FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
                if row is None or row["status"] != "queued" or row["owner_telegram_user_id"] != telegram_user_id:
                    self.db.commit()
                    return False
                cur = self.db.execute(
                    "UPDATE jobs SET status='cancelled',finished_at=?,error='Cancelled by owner' WHERE id=? AND status='queued' AND owner_telegram_user_id=?",
                    (self.now(), job_id, telegram_user_id),
                )
                self.db.commit()
                return cur.rowcount == 1
            except Exception:
                self.db.rollback()
                raise

    def renew_job_lease(self, job_id, lease_generation):
        """Only the current claim may extend its lease."""
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE jobs SET started_at=? WHERE id=? AND status='running' AND lease_generation=?",
                (self.now(), job_id, lease_generation),
            )
            self.db.commit()
            return cur.rowcount == 1

    def _queue_job_notifications(self, job, status, result, allowed_owners, now):
        if job["kind"] == "owner_brief" and not result:
            return
        allowed = {x for x in allowed_owners if type(x) is int and x > 0}
        try:
            payload = json.loads(job["payload"])
        except (ValueError, TypeError):
            return
        if not isinstance(payload, dict):
            return
        owner = job["owner_telegram_user_id"]
        chat = payload.get("telegram_chat_id")
        if type(owner) is int and owner in allowed and type(chat) is int and chat == owner:
            recipients = [owner]
        elif owner is None and (job["kind"] in ("daily_research", "evidence_digest") or
                                (job["kind"] == "opportunity_review" and payload.get("scheduled") is True)):
            recipients = sorted(allowed)
        else:
            recipients = []
        jid = job["id"]
        body = (f"Skynet: задача #{jid} завершена\n\n{str(result)[:12000]}" if status == "done" else
                f"Skynet: задача #{jid}: {status}. Проверь /tasks и /result {jid}.")
        if job["kind"] == "deepseek_chat":
            body = str(result) if status == "done" else (
                f"DeepSeek не ответил. Проверь /ai и /result {jid}. Повтор автоматически не отправлялся.")
        from .director_core import safe_reply
        body = safe_reply(body)
        # Store each chunk independently; never retry a previously confirmed chunk.
        for recipient in recipients:
            for part, pos in enumerate(range(0, len(body), 1800)):
                self.db.execute(
                    "INSERT OR IGNORE INTO notification_outbox(job_id,recipient,part,message,available_at) VALUES(?,?,?,?,?)",
                    (jid, recipient, part, body[pos:pos+1800], now))

    def _finish_terminal(self, job_id, result, error, lease_generation, allowed_owners):
        now = self.now()
        status = "done" if error is None else "failed"
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute("SELECT * FROM jobs WHERE id=? AND status='running' AND lease_generation=?",
                                      (job_id, lease_generation)).fetchone()
                if row is None:
                    self.db.commit()
                    return False
                if row["kind"] == "deepseek_chat" and status == "done":
                    from .owner_plan import ReviewedTask
                    # Only the local analysis can supply a version. Commit it with
                    # the result and outbox under the same lease, never in the reply.
                    fields = json.loads(row["payload"])
                    if isinstance(fields, dict) and ("reviewed_plan" in fields or isinstance(result, ReviewedTask)):
                        fields.pop("reviewed_plan", None)
                        if isinstance(result, ReviewedTask):
                            fields["reviewed_plan"] = result.plan_version
                        self.db.execute("UPDATE jobs SET payload=? WHERE id=?",
                                        (json.dumps(fields, ensure_ascii=False), job_id))
                self.db.execute("UPDATE jobs SET status=?,finished_at=?,result=?,error=? WHERE id=?",
                                (status, now, result, error, job_id))
                self._queue_job_notifications(row, status, result, allowed_owners, now)
                self.db.commit()
                if row["kind"]=="deepseek_chat":
                    from .dev_engine import WAKE
                    WAKE.set()
                return True
            except Exception:
                self.db.rollback()
                raise

    def finish_job(self, job_id, result, lease_generation, allowed_owners=()):
        return self._finish_terminal(job_id, result, None, lease_generation, allowed_owners)

    def fail_job(self, job_id, error, lease_generation, allowed_owners=()):
        return self._finish_terminal(job_id, None, str(error)[:2000], lease_generation, allowed_owners)

    def claim_notification(self):
        now = datetime.now(timezone.utc)
        stamp = now.isoformat()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                # Expired in-flight sends are ambiguous; bounded at-least-once delivery.
                self.db.execute("UPDATE notification_outbox SET status='dead_letter',error='delivery attempts exhausted' "
                                "WHERE status='sending' AND lease_until<=? AND attempts>=5", (stamp,))
                row = self.db.execute(
                    "SELECT n.* FROM notification_outbox n WHERE n.attempts<5 "
                    "AND ((n.status='pending' AND n.available_at<=?) OR (n.status='sending' AND n.lease_until<=?)) "
                    "AND NOT EXISTS(SELECT 1 FROM notification_outbox p WHERE p.job_id=n.job_id AND p.recipient=n.recipient "
                    "AND p.part<n.part AND p.status IN ('pending','sending')) ORDER BY n.id LIMIT 1",
                    (stamp, stamp)).fetchone()
                if not row:
                    self.db.commit()
                    return None
                self.db.execute("UPDATE notification_outbox SET status='sending',attempts=attempts+1,lease_until=? WHERE id=?",
                                ((now+timedelta(minutes=2)).isoformat(), row["id"]))
                result = dict(self.db.execute("SELECT * FROM notification_outbox WHERE id=?", (row["id"],)).fetchone())
                self.db.commit()
                return result
            except Exception:
                self.db.rollback()
                raise

    def settle_notification(self, notification_id, attempt, *, success=False, permanent=False):
        now = datetime.now(timezone.utc)
        status = "sent" if success else ("dead_letter" if permanent or attempt>=5 else "pending")
        available = (now + timedelta(seconds=min(900, 30*2**max(0, attempt-1)))).isoformat()
        with self._db_lock:
            cur = self.db.execute(
                "UPDATE notification_outbox SET status=?,available_at=?,lease_until=NULL,error=? "
                "WHERE id=? AND status='sending' AND attempts=?",
                (status, available, None if success else "delivery failed", notification_id, attempt))
            self.db.commit()
            return cur.rowcount == 1

    def telegram_offset(self, bot_key):
        with self._db_lock:
            row = self.db.execute("SELECT next_offset,updated_at FROM telegram_cursors WHERE bot_key=?", (bot_key,)).fetchone()
            if row is None:
                return 0
            # Telegram may choose a new random update sequence after a week of silence.
            if datetime.now(timezone.utc) - datetime.fromisoformat(row["updated_at"]) >= timedelta(days=6):
                self.db.execute("DELETE FROM telegram_cursors WHERE bot_key=?", (bot_key,))
                self.db.commit()
                return 0
            return row["next_offset"]

    def record_telegram_update(self, bot_key, update_id, success):
        """Advance only after handling, or an explicit bounded dead-letter decision.
        Local job enqueue is separately idempotent. Network acknowledgement is at-least-once.
        """
        if type(update_id) is not int or not 0 <= update_id < 2**63-1:
            raise ValueError("Invalid Telegram update ID")
        now = self.now()
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute("SELECT * FROM telegram_cursors WHERE bot_key=?", (bot_key,)).fetchone()
                offset = row["next_offset"] if row else 0
                if update_id < offset:
                    self.db.commit()
                    return offset
                failures = 0 if success else (row["failures"]+1 if row and row["failed_update"]==update_id else 1)
                advance = success or failures >= 3
                if not success and advance:
                    self.db.execute("INSERT INTO events(level,event,details,created_at) VALUES(?,?,?,?)",
                                    ("error","telegram_update_dead_letter",json.dumps({"update_id":update_id}),now))
                offset = update_id+1 if advance else offset
                self.db.execute("INSERT INTO telegram_cursors(bot_key,next_offset,updated_at,failed_update,failures) VALUES(?,?,?,?,?) "
                                "ON CONFLICT(bot_key) DO UPDATE SET next_offset=excluded.next_offset,updated_at=excluded.updated_at,"
                                "failed_update=excluded.failed_update,failures=excluded.failures",
                                (bot_key,offset,now,None if advance else update_id,0 if advance else failures))
                self.db.commit()
                return offset
            except Exception:
                self.db.rollback()
                raise

    def reserve_usage(self, estimated_cost, max_calls, daily_budget, monthly_budget, *, trial=None, lane=None):
        """Atomically reserve one API call and its conservative estimated cost."""
        if not all(math.isfinite(v) and v > 0 for v in (estimated_cost, daily_budget, monthly_budget)):
            return None
        day=self.today()
        month=day[:7] + '-%'
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                usage=self.db.execute("SELECT COUNT(*) calls,COALESCE(SUM(estimated_usd),0) cost FROM usage WHERE day=?",(day,)).fetchone()
                reserved=self.db.execute("SELECT COUNT(*) calls,COALESCE(SUM(estimated_usd),0) cost FROM model_reservations WHERE day=?",(day,)).fetchone()
                if max_calls <= 0 or int(usage['calls'])+int(reserved['calls']) >= max_calls:
                    self.db.rollback(); return None
                if daily_budget <= 0 or float(usage['cost'])+float(reserved['cost'])+estimated_cost > daily_budget:
                    self.db.rollback(); return None
                monthly_used=self.db.execute("SELECT COALESCE(SUM(estimated_usd),0) FROM usage WHERE day LIKE ?",(month,)).fetchone()[0]
                monthly_reserved=self.db.execute("SELECT COALESCE(SUM(estimated_usd),0) FROM model_reservations WHERE day LIKE ?",(month,)).fetchone()[0]
                if monthly_used + monthly_reserved + estimated_cost > monthly_budget:
                    self.db.rollback(); return None
                # All network clients supply a lane. Preserve the general ledger
                # primitive for offline accounting and historical budget checks.
                if lane is not None and not spend_guard.fits(self.db, day, lane, estimated_cost):
                    self.db.rollback()
                    return None
                if trial is not None:
                    until,category = trial
                    expiry = datetime.fromisoformat(until)
                    now = datetime.now(timezone.utc)
                    if (expiry.tzinfo is None or not now < expiry <= now+timedelta(days=30)
                            or self.is_paused()):
                        self.db.rollback()
                        return None
                    # Fixed window, no month rollover. Count dispatched worst-case amounts even on timeout.
                    caps = {"planning":10,"analysis":15,"engineering":25}
                    key = "director-budget:v1"
                    record = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                    ledger = json.loads(record[0]) if record else {"until":until,"used":{}}
                    used = ledger["used"]
                    micros = math.ceil(estimated_cost*1_000_000)
                    if (ledger["until"]!=until or category not in caps or
                            used.get(category,0)+micros>caps[category]*1_000_000 or
                            sum(used.values())+micros>50_000_000):
                        self.db.rollback()
                        return None
                    used[category] = used.get(category,0)+micros
                    self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                    (key,json.dumps(ledger)))
                cur=self.db.execute("INSERT INTO model_reservations(day,estimated_usd,created_at) VALUES(?,?,?)",(day,estimated_cost,self.now()))
                spend_guard.mark(self.db, cur.lastrowid, lane)
                self.db.commit(); return cur.lastrowid
            except Exception:
                self.db.rollback(); raise
    def complete_usage_reservation(self, reservation_id, model, input_tokens, output_tokens, cost, uncertain=False):
        if not math.isfinite(cost) or cost < 0 or any(type(v) is not int or v < 0 for v in (input_tokens, output_tokens)):
            raise ValueError('Invalid usage data.')
        with self._db_lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row=self.db.execute("SELECT day FROM model_reservations WHERE id=?",(reservation_id,)).fetchone()
                if row is None: raise RuntimeError("Model usage reservation was lost.")
                used=self.db.execute("INSERT INTO usage(provider,model,day,input_tokens,output_tokens,estimated_usd,created_at) VALUES(?,?,?,?,?,?,?)",("openai-compatible-uncertain" if uncertain else "openai-compatible",model,row['day'],input_tokens,output_tokens,cost,self.now()))
                spend_guard.settle(self.db, reservation_id, used.lastrowid)
                self.db.execute("DELETE FROM model_reservations WHERE id=?",(reservation_id,))
                self.db.commit()
            except Exception:
                self.db.rollback(); raise
    def release_usage_reservation(self, reservation_id):
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            spend_guard.settle(self.db, reservation_id)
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
            outbox={r["status"]:r["n"] for r in self.db.execute("SELECT status,COUNT(*) n FROM notification_outbox GROUP BY status")}
            return {"jobs":jobs,"notifications":outbox,"research_sources":self.research_source_summary(),"calls_today":calls,"estimated_cost_today_usd":round(cost,6),"paused":bool(p and p['value']=='1'),"last_event":dict(last) if last else None}
    def brief_enabled(self, owner):
        with self._db_lock:
            return not self.db.execute("SELECT 1 FROM settings WHERE key=? AND value='off'",
                                       (f"brief:{owner}",)).fetchone()

    def set_brief(self, owner, enabled):
        with self._db_lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                            (f"brief:{owner}", "on" if enabled else "off"))

    def activity_counts(self, owner, start, end):
        with self._db_lock:
            notices = self.db.execute("""
                SELECT count(*) received, count(CASE WHEN status IN ('manual','unverified') THEN 1 END) review
                FROM owner_notices WHERE owner=? AND received>=? AND received<?""", (owner,start,end)).fetchone()
            jobs = self.db.execute("""
                SELECT count(CASE WHEN status='done' THEN 1 END) done,
                       count(CASE WHEN status IN ('failed','dead_letter') THEN 1 END) failed
                FROM jobs WHERE owner_telegram_user_id=? AND kind!='owner_brief'
                AND finished_at>=? AND finished_at<?""", (owner,start,end)).fetchone()
            sources = self.db.execute("""
                SELECT count(CASE WHEN status='done' AND result LIKE 'Сохранён публичный источник:%' THEN 1 END) collected,
                       count(CASE WHEN status IN ('failed','dead_letter') THEN 1 END) source_failed
                FROM jobs WHERE kind='source_collect' AND owner_telegram_user_id IS NULL
                AND finished_at>=? AND finished_at<?""", (start,end)).fetchone()
            return {**notices, **jobs, **sources}

    def latest_review(self, owner):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key=?", (f"review:{owner}",)).fetchone()
            return json.loads(row[0]) if row else {}

    def save_review(self, owner, day, report):
        with self._db_lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                            (f"review:{owner}", json.dumps(dict(day=day, report=report), ensure_ascii=False)))

    def dialogue_counts(self, owner):
        with self._db_lock:
            end = datetime.fromisoformat(self.now())
            period = (owner, (end-timedelta(days=1)).isoformat(), end.isoformat())
            jobs = self.db.execute("""
                SELECT count(CASE WHEN status='done' THEN 1 END),
                       count(CASE WHEN status IN ('failed','dead_letter') THEN 1 END)
                FROM jobs WHERE owner_telegram_user_id=?
                AND kind NOT IN ('deepseek_chat','owner_brief','cloud_exam','flash_exam')
                AND finished_at>=? AND finished_at<?""", period).fetchone()
            orders = self.db.execute("""
                SELECT count(*), count(CASE WHEN status IN ('manual','unverified') THEN 1 END)
                FROM owner_notices WHERE owner=? AND received>=? AND received<?""", period).fetchone()
            return dict(done=jobs[0], failed=jobs[1], received=orders[0], review=orders[1])

    def chat_spent_micros(self, day):
        with self._db_lock:
            total, daily = self.db.execute("""
                SELECT coalesce(sum(round(estimated_usd*1000000)),0),
                       coalesce(sum(CASE WHEN day=? THEN round(estimated_usd*1000000) END),0)
                FROM usage WHERE provider='deepseek-pilot'""",(day,)).fetchone()
            return int(total), int(daily)

    def set_chat_access(self, owner, enabled):
        with self._db_lock, self.db:
            if enabled:
                expiry = (datetime.fromisoformat(self.now()) + timedelta(days=30)).isoformat()
                self.db.execute("INSERT OR IGNORE INTO settings VALUES('chat_expiry',?)", (expiry,))
            if not enabled:
                self.db.execute("DELETE FROM settings WHERE key=?", (f"owner-draft:v1:{owner}",))
            self.db.execute("INSERT OR REPLACE INTO settings VALUES('chat_owner',?)",
                            (str(owner) if enabled else "off",))

    def chat_access(self, owner):
        with self._db_lock:
            values = dict(self.db.execute("SELECT key,value FROM settings WHERE key IN ('chat_owner','chat_expiry')"))
            if values.get("chat_owner") == str(owner) and values.get("chat_expiry","") > self.now():
                return values["chat_expiry"]
            return None

    def reserve_direct_chat(self, owner, job_id, micros):
        if type(micros) is not int or not 0 < micros <= 100000:
            return False
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            now = self.now()
            if not self.chat_access(owner) or self.is_paused():
                return False
            day = now[:10]
            if not spend_guard.fits(self.db, day, "fast", micros/1000000):
                return False
            total, daily = self.chat_spent_micros(day)
            if total+micros > 1000000 or daily+micros > 100000:
                return False
            if not self.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                                   ("deepseek-job:"+str(job_id),now)).rowcount:
                return False
            row_id = self.db.execute("""INSERT INTO usage(provider,model,day,input_tokens,output_tokens,estimated_usd,created_at)
                VALUES('deepseek-pilot','deepseek-flash',?,0,0,?,?)""",(day,micros/1000000,now)).lastrowid
            self.db.execute("UPDATE settings SET value=? WHERE key=?",
                            ("usage:"+str(row_id),"deepseek-job:"+str(job_id)))
            return True

    def settle_chat(self, job_id, inputs, outputs):
        # Only release the surplus of a confirmed response at peak uncached rates.
        if not all(type(x) is int and x > 0 for x in (inputs,outputs)):
            return
        micros = (inputs*3 + outputs*12 + 9)//10
        with self._db_lock, self.db:
            self.db.execute("""UPDATE usage SET input_tokens=?,output_tokens=?,estimated_usd=?
                WHERE provider='deepseek-pilot' AND input_tokens=0 AND output_tokens=0
                AND round(estimated_usd*1000000)>=?
                AND 'usage:'||id=(SELECT value FROM settings WHERE key=?)""",
                (inputs,outputs,micros/1000000,micros,"deepseek-job:"+str(job_id)))

    def reserve_free_probe(self):
        # One durable reservation per UTC day, including failed attempts.
        with self._db_lock, self.db:
            day = self.now()[:10]
            return self.db.execute(
                "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')",
                ("free_probe:" + day,)
            ).rowcount == 1

    def is_paused(self):
        with self._db_lock:
            row=self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone(); return bool(row and row['value']=='1')
    def set_paused(self, paused):
        with self._db_lock:
            self.db.execute("INSERT INTO settings(key,value) VALUES('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if paused else '0',)); self.db.commit()
        self.wake_workers()
        from .dev_engine import WAKE
        WAKE.set()
    def close(self): self.db.close()

    def set_diary_counts(self, owner, post, values):
        with self._db_lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                            (f"diary:{owner}:{post}", json.dumps(values)))

    def diary_counts(self, owner):
        with self._db_lock:
            return {int(k.split(":")[-1]): json.loads(v) for k, v in self.db.execute(
                "SELECT key,value FROM settings WHERE key GLOB ?", (f"diary:{owner}:[1-7]",))}

    def save_exam_answers(self, owner, name, answers):
        with self._db_lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                            (f"order-exam-v1:{owner}:{name}", json.dumps(answers)))

    def exam_answers(self, owner):
        with self._db_lock:
            return {key.rsplit(":",1)[1]:json.loads(value) for key,value in self.db.execute(
                "SELECT key,value FROM settings WHERE key GLOB ? ORDER BY key", (f"order-exam-v1:{owner}:*",))}

    def begin_flash_exam(self, owner):
        # Only explicit approval may resume a balance-only failure.
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            pending = json.dumps(dict(owner=owner, status="pending"))
            if self.db.execute("SELECT 1 FROM settings WHERE key='flash-attempt-v1'").fetchone():
                return False
            row = self.flash_exam(owner)
            if row.get("status") == "balance" and row.get("attempted") is False:
                self.db.execute("UPDATE settings SET value=? WHERE key='flash-exam-v1'",(pending,))
                return True
            return self.db.execute(
                "INSERT OR IGNORE INTO settings VALUES('flash-exam-v1',?)", (pending,)).rowcount == 1

    def flash_exam(self, owner):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key='flash-exam-v1'").fetchone()
            data = json.loads(row[0]) if row else {}
            return data if data.get("owner") == owner else {}

    def reserve_flash_exam(self, owner, micros):
        if type(micros) is not int or not 0 < micros <= 10000:
            return False
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.is_paused() or self.flash_exam(owner).get("status") != "pending":
                return False
            now = self.now()
            if not spend_guard.fits(self.db, now[:10], "fast", micros/1000000):
                return False
            if not self.db.execute("INSERT OR IGNORE INTO settings VALUES('flash-attempt-v1',?)",
                                   (now,)).rowcount:
                return False
            self.db.execute("""INSERT INTO usage(provider,model,day,input_tokens,output_tokens,estimated_usd,created_at)
                VALUES('deepseek-pilot','deepseek-flash',?,0,0,?,?)""",(now[:10],micros/1000000,now))
            return True

    def finish_flash_exam(self, owner, state):
        with self._db_lock, self.db:
            if self.flash_exam(owner).get("status") == "pending":
                self.db.execute("UPDATE settings SET value=? WHERE key='flash-exam-v1'",
                                (json.dumps(dict(state, owner=owner)),))

    def director_records(self, owner):
        if type(owner) is not int or owner <= 0:
            raise ValueError("Owner required")
        with self._db_lock:
            rows = self.db.execute("SELECT value FROM settings WHERE key GLOB ?",
                                   (f"director-note-v1:{owner}:*",)).fetchall()
            return sorted((json.loads(row[0]) for row in rows), key=lambda r:r["id"], reverse=True)

    def add_director_record(self, owner, message_id, kind, text):
        if (type(message_id) is not int or not 0 < message_id < 10**18
                or kind not in {"goal", "decision"} or not 1 <= len(text) <= 280):
            raise ValueError("Invalid note")
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            records = self.director_records(owner)
            if any(r["id"] == message_id for r in records):
                return True
            if len(records) >= 10:
                return False
            self.db.execute("INSERT INTO settings VALUES(?,?)", (f"director-note-v1:{owner}:{message_id}",
                            json.dumps(dict(id=message_id,kind=kind,text=text,created=self.now()))))
            return True

    def remove_director_record(self, owner, number):
        if type(owner) is not int or owner <= 0 or type(number) is not int:
            raise ValueError("Invalid record")
        with self._db_lock, self.db:
            return self.db.execute("DELETE FROM settings WHERE key=?",
                                   (f"director-note-v1:{owner}:{number}",)).rowcount == 1

    def save_director_score(self, owner, version, name, result):
        with self._db_lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                            (f"business-test:{version}:{owner}:{name}", json.dumps(result)))

    def director_scores(self, owner, version):
        with self._db_lock:
            return {k.rsplit(":",1)[1]: json.loads(v) for k,v in self.db.execute(
                "SELECT key,value FROM settings WHERE key GLOB ? ORDER BY key",
                (f"business-test:{version}:{owner}:*",))}

    def rate_dialogue(self, owner, job_id, rating):
        if rating not in ("+", "-"):
            return False
        with self._db_lock, self.db:
            return self.db.execute("""INSERT OR REPLACE INTO settings(key,value)
                SELECT 'chat-rating:'||id,? FROM jobs WHERE id=? AND owner_telegram_user_id=?
                AND kind='deepseek_chat' AND status='done'""",(rating,job_id,owner)).rowcount == 1

    def dialogue_metrics(self, owner):
        cutoff = (datetime.fromisoformat(self.now())-timedelta(days=30)).isoformat()
        with self._db_lock:
            rows = self.db.execute("""SELECT j.id,j.status,
                (SELECT min(n.status='sent') FROM notification_outbox n
                 WHERE n.job_id=j.id AND n.recipient=j.owner_telegram_user_id) AS accepted,
                (julianday(j.finished_at)-julianday(j.created_at))*86400 AS seconds,
                coalesce(u.model,'Без данных о модели') AS model,
                u.estimated_usd+coalesce(extra.estimated_usd,0) as estimated_usd,r.value AS rating
                FROM jobs j LEFT JOIN settings s ON s.key='deepseek-job:'||j.id
                LEFT JOIN usage u ON s.value LIKE 'usage:%' AND u.id=cast(substr(s.value,7) AS INTEGER)
                LEFT JOIN settings step ON step.key='deepseek-job:'||j.id||':tools'
                LEFT JOIN usage extra ON step.value='usage:'||extra.id
                LEFT JOIN settings r ON r.key='chat-rating:'||j.id
                WHERE j.owner_telegram_user_id=? AND j.kind='deepseek_chat'
                AND j.status IN ('done','failed','dead_letter') AND j.finished_at>=?
                ORDER BY j.finished_at DESC,j.id DESC LIMIT 100""",(owner,cutoff)).fetchall()
            return [dict(row) for row in rows]

    def market_state(self, feed="fl"):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key=?", (feed+"-rss:v1",)).fetchone()
            return json.loads(row[0]) if row else {}

    def market_histories(self, feeds, *, with_reasons=False):
        """Read the selected feed windows in one SQLite snapshot, separately from hot card state."""
        keys = {"market-window:v1:"+feed:feed for feed in feeds}
        if not keys:
            return {}
        with self._db_lock:
            query = list(keys)
            if with_reasons:
                query.extend("market-reasons:v1:"+feed for feed in keys.values())
            slots = ",".join("?" for _ in query)
            rows = dict(self.db.execute(f"SELECT key,value FROM settings WHERE key IN ({slots})",query))
            result = {feed:json.loads(rows[k]) for k,feed in keys.items() if k in rows}
            if with_reasons:
                for feed, history in result.items():
                    details = json.loads(rows.get("market-reasons:v1:"+feed,"{}"))
                    for row in history:
                        if str(row[0]) in details:
                            row.append(details[str(row[0])])
            return result

    def update_market(self, change, feed="fl", *, observation=None):
        """Serialize short, local changes only. Never run I/O inside the transaction."""
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self.market_state(feed)
            result = change(state)
            if result is not None:
                self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                (feed+"-rss:v1", json.dumps(state, ensure_ascii=False)))
                if observation is not None:
                    from .market_window import append
                    history = self.market_histories((feed,)).get(feed,[])
                    # Keep the original triples readable by older deployments.
                    window = append(history,observation[:3])
                    key = "market-reasons:v1:"+feed
                    old = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                    details = json.loads(old[0]) if old else {}
                    details = {str(row[0]):details[str(row[0])] for row in window[:-1] if str(row[0]) in details}
                    if len(observation)>3:
                        details[str(observation[0])] = observation[3]
                    self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                    (key,json.dumps(details,separators=(",",":"))))
                    self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                    ("market-window:v1:"+feed,json.dumps(window,separators=(",",":"))))
            return result

    def repair_counts(self, repairs):
        """Count known repair proposals without loading descriptions or evidence."""
        counts = {"proposed": 0, "historical": 0}
        if not repairs:
            return counts
        slots = ",".join("(?,?,?)" for _ in repairs)
        params = [v for k, pair in repairs.items() for v in (k, *pair)]
        with self._db_lock:
            rows = self.db.execute(
                "SELECT status, COUNT(*) FROM capability_proposals "
                "WHERE status IN ('proposed','historical') "
                f"AND (capability_id,title,problem) IN (VALUES {slots}) GROUP BY status",
                params)
            counts.update((row[0], row[1]) for row in rows)
        return counts

    def learning_snapshot(self):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key='learning:v1'").fetchone()
            return json.loads(row[0]) if row else {}

    def apply_learning(self, previous, snapshot, skills, gaps, *, repairs=None, mentor_packet=None):
        """CAS protects against concurrent observers. Only fixed application labels are passed in."""
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.is_paused() or previous != self.learning_snapshot():
                return False
            now = self.now()
            for key,(label, version, evidence) in skills.items():
                passed = snapshot["checks"][key]
                # No changes to existing registry permissions, versions or approval decisions.
                if passed:
                    self.db.execute("""INSERT OR IGNORE INTO capabilities
                        (capability_id,name,description,version,status,permissions,dependencies,
                         test_evidence,last_verified_at,created_at,updated_at)
                        VALUES(?,?,?,?,'reviewed','[]','[]',?,?,?,?)""",
                        (key,label,"Локальная проверка на учебных данных",version,evidence,now,now,now))
                    self.db.execute("""UPDATE capabilities SET last_verified_at=?,updated_at=?
                        WHERE capability_id=? AND version=? AND test_evidence=? AND status='reviewed'""",
                        (now,now,key,version,evidence))
                note_key = "self-check:"+key+":"+version
                if not self.db.execute("SELECT 1 FROM knowledge_items WHERE knowledge_key=?",(note_key,)).fetchone():
                    self.db.execute("""INSERT INTO knowledge_items
                        (knowledge_key,title,category,content,source_refs,confidence,created_at,updated_at)
                        VALUES(?,?,'engineering',?,?,1.0,?,?)""",
                        (note_key,label,"Повторная проверка через "+evidence,json.dumps([evidence]),now,now))
            # Keep closed episodes for audit. Only automatically generated repair
            # proposals with the known title, problem and dated evidence qualify.
            archived = []
            for key, (title, problem) in (repairs or {}).items():
                if not key.startswith("repair-") or key[7:] not in snapshot.get("checks", {}):
                    continue
                if key in gaps and len(gaps[key][2]) >= 2:
                    continue
                rows = self.db.execute(
                    "SELECT id,source_refs FROM capability_proposals WHERE capability_id=? "
                    "AND title=? AND problem=? AND status='proposed'",
                    (key, title, problem)).fetchall()
                for row in rows:
                    refs = json.loads(row["source_refs"])
                    try:
                        dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in refs]
                    except (TypeError, ValueError):
                        continue
                    if len(dates) < 2 or any((b-a).days != 1 for a,b in zip(dates, dates[1:])):
                        continue
                    self.db.execute("UPDATE capability_proposals SET status='historical',updated_at=? "
                                    "WHERE id=? AND status='proposed'", (now, row["id"]))
                    archived.append(key)
            actions = {}
            for key,(title,problem,refs) in gaps.items():
                # A proposed, disabled or retired tool must never be reactivated by this process.
                existing = self.db.execute("SELECT status FROM capabilities WHERE capability_id=?",(key,)).fetchone()
                known = self.db.execute("""SELECT 1 FROM knowledge_items WHERE knowledge_key=?
                    AND (expires_at IS NULL OR expires_at>?)""",(key,now)).fetchone()
                prior = self.db.execute("""SELECT id,status,recurrence_count FROM capability_proposals
                    WHERE capability_id=? ORDER BY id DESC LIMIT 1""",(key,)).fetchone()
                if existing:
                    actions[key] = "reuse" if existing[0]=="active" else "inspect"
                elif known:
                    actions[key] = "knowledge"
                elif prior and prior["status"] != "historical":
                    actions[key] = "backlog" if prior["status"]=="proposed" else "decided"
                elif len(refs)>=2:
                    self.db.execute("""INSERT INTO capability_proposals
                        (capability_id,title,problem,source_refs,recurrence_count,status,created_at,updated_at)
                        VALUES(?,?,?,?,?,'proposed',?,?)""",(key,title,problem,json.dumps(refs),len(refs),now,now))
                    actions[key] = "backlog"
                else:
                    actions[key] = "observe"
            if snapshot.get("day") == previous.get("day"):
                archived.extend(previous.get("archived_repairs", []))
            if archived:
                snapshot["archived_repairs"] = sorted(set(archived))
            snapshot["actions"] = actions
            # Finalize against the same decisions as the backlog, before committing.
            if mentor_packet is not None:
                snapshot["mentor"] = mentor_packet(snapshot)
            if snapshot == previous:
                return False
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('learning:v1',?)",
                            (json.dumps(snapshot),))
            return True

    def desk_result(self, owner, signature):
        with self._db_lock:
            row = self.db.execute(
                "SELECT status,result FROM jobs WHERE kind='desk_review' AND owner_telegram_user_id=? AND idempotency_key=?",
                (owner,f"desk:v1:{owner}:{signature}")).fetchone()
            return dict(row) if row else None

    def trial_results(self, owner):
        with self._db_lock:
            return [dict(row) for row in self.db.execute(
                "SELECT id,status,result FROM jobs WHERE kind='director_trial' AND owner_telegram_user_id=? "
                "ORDER BY id DESC LIMIT 3",(owner,))]

    def probe_status(self, owner, key):
        with self._db_lock:
            row = self.db.execute(
                "SELECT id,status FROM jobs WHERE kind='work_probe' AND owner_telegram_user_id=? AND idempotency_key=?",
                (owner,key)).fetchone()
            return dict(row) if row else None

    def sales_snapshot(self, owner):
        with self._db_lock:
            row = self.db.execute("SELECT value FROM settings WHERE key=?",(f"sales:v1:{owner}",)).fetchone()
            return json.loads(row[0]) if row else {}

    def save_sales(self, owner, previous, snapshot):
        with self._db_lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.is_paused() or previous != self.sales_snapshot(owner):
                return False
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                            (f"sales:v1:{owner}",json.dumps(snapshot,ensure_ascii=False)))
            return True
