"""Small durable write fence for fixed offline adapter tasks, independent of site state."""
from contextlib import closing
import hashlib
from pathlib import Path
import re
import sqlite3
import tempfile


class Checkpoints:
    def __init__(self, path, batch):
        if not isinstance(batch,str) or not re.fullmatch(r"[a-z0-9-]{1,48}",batch):
            raise ValueError("Invalid batch")
        self.batch = batch
        self.db = sqlite3.connect(path,timeout=3)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS checkpoints(
            batch TEXT NOT NULL, item TEXT NOT NULL, fingerprint TEXT NOT NULL,
            phase TEXT NOT NULL CHECK(phase IN ('pending','verified')),
            PRIMARY KEY(batch,item))""")

    def close(self):
        self.db.close()

    def decide(self,key,expected,observed):
        """Return write only after a committed first reservation. Never repeat an uncertain click."""
        if not re.fullmatch(r"case[0-9]{1,2}",key) or not isinstance(observed,str) or not expected:
            raise ValueError("Invalid task or readback")
        fingerprint = hashlib.sha256(expected.encode()).hexdigest()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT fingerprint,phase FROM checkpoints WHERE batch=? AND item=?",
                                  (self.batch,key)).fetchone()
            if row and row[0]!=fingerprint:
                return "changed"
            if observed:
                if observed!=expected:
                    return "conflict"
                self.db.execute("""INSERT INTO checkpoints VALUES(?,?,?,'verified')
                    ON CONFLICT(batch,item) DO UPDATE SET phase='verified'""",(self.batch,key,fingerprint))
                return "existing"
            if row:
                return "uncertain" if row[1]=="pending" else "missing"
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?,'pending')",(self.batch,key,fingerprint))
            return "write"

    def totals(self):
        return dict(self.db.execute("SELECT phase,count(*) FROM checkpoints WHERE batch=? GROUP BY phase",
                                    (self.batch,)))


def exercise(seed):
    """Simulate interruption between the site's commit and acknowledgement, then reopen."""
    from .invoice_worker import HEADER,run_queue
    raw = (HEADER+f"\nX;kg;{seed%31+1};1;2").encode()
    records = {"case1":(raw,"2"),"case2":(b"damaged","0"),"case3":(raw,"3")}
    saved = {}
    def interrupted(key,value):
        saved[key] = value
        raise InterruptedRun()
    def commit(key,value):
        if key in saved:
            raise AssertionError("Repeated write")
        saved[key] = value
    def read(key):
        return saved.get(key,"")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"recovery.db"
        with closing(Checkpoints(path,"training")) as first:
            try:
                run_queue(list(records),records.__getitem__,interrupted,read,journal=first)
            except InterruptedRun:
                pass
            if first.totals()!={"pending":1}:
                return False
        with closing(Checkpoints(path,"training")) as second:
            result = run_queue(list(records),records.__getitem__,commit,read,journal=second)
            return (result==dict(existing=1,invalid=1,checked=1,failed=0)
                    and second.totals()=={"verified":2} and set(saved)=={"case1","case3"})


class InterruptedRun(Exception):
    """Test fault injected after save and before the independent confirmation."""
