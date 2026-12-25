"""Stage 2 #51. Only trusted controllers can register and retire versions."""
import hashlib
import json
import sqlite3

from .text_exam import candidate, execute

LOOKUP = "SELECT program FROM skills WHERE task=? AND version=? AND pin=? AND revoked=0"
TASK = "asset-title"
CONTROLS = {
    "sound": (("Mix: TAKE.3.WAV", "take.3"), ("FX: R: A .aif", "r: a")),
    "print": (("Press:  BOOK.V2.PDF", "book.v2"), ("Proof: A:  B .SVG", "a:  b"),
              ("Draft: Cover_2", "cover_2")),
}


def _pin(task, version, controls):
    if task != TASK or type(version) is not int or not 1 <= version <= 2**31-1:
        raise ValueError("Unknown task or invalid version")
    if controls != CONTROLS:
        raise ValueError("Unexpected qualification suite")
    data = json.dumps([task, version, controls], sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


class Library:
    def __init__(self, path):
        self.path = path
        if not str(path) or str(path) == ":memory:":
            raise ValueError("Persistent storage required")
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS skills(
                task TEXT, version INTEGER, pin TEXT NOT NULL, program TEXT NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(task,version))""")

    def register(self, task, version, controls):
        pin = _pin(task, version, controls)
        program = candidate()
        if not all(execute(program, x) == y for suite in CONTROLS.values() for x,y in suite):
            raise ValueError("Transfer failed")
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO skills(task,version,pin,program) VALUES(?,?,?,?)",
                       (task, version, pin, json.dumps(program)))

    def revoke(self, task, version):
        _pin(task, version, CONTROLS)
        with sqlite3.connect(self.path) as db:
            if not db.execute("UPDATE skills SET revoked=1 WHERE task=? AND version=?",
                              (task,version)).rowcount:
                raise LookupError("Unknown version")

    def apply(self, task, version, profession, controls, text):
        pin = _pin(task,version,controls)
        if profession not in CONTROLS or type(text) is not str or not text.isascii() or ":" not in text:
            raise ValueError("Outside scope")
        with sqlite3.connect(self.path) as db:
            # Serialize use with revocation. No callable or executable plan escapes.
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(LOOKUP, (task,version,pin)).fetchone()
            if row is None:
                raise LookupError("Unavailable")
            program = json.loads(row[0])
            if program != ["lower","after_first_colon","before_last_dot","trim"]:
                raise ValueError("Unrecognized recipe")
            if not all(execute(tuple(program),x)==y for x,y in CONTROLS[profession]):
                raise ValueError("Control failure")
            return execute(tuple(program),text)
