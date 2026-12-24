"""Audit 19. Trusted examiner only, using a separate private SQLite file.

Keep the answer key outside the repository and away from the reviewer. The
caller binds opaque item IDs to fixed artifacts and supplies the verified Git
SHA and final observations. Units are simulated, never a billing record.
"""
from contextlib import contextmanager
import json
import re


def _id(value):
    return type(value) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", value)


@contextmanager
def _transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def _check(exam_id, sha):
    if not _id(exam_id) or type(sha) is not str or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("invalid exam binding")


def begin(db, exam_id, sha, labels):
    """Freeze one key before review. True denotes a valid answer."""
    _check(exam_id, sha)
    if (type(labels) is not dict or not 1 <= len(labels) <= 10000
            or any(not _id(k) or type(v) is not bool for k, v in labels.items())):
        raise ValueError("invalid key")
    key = json.dumps(labels, sort_keys=True)
    with _transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS review_exams(
            id TEXT PRIMARY KEY, sha TEXT NOT NULL, labels TEXT NOT NULL,
            cancelled INTEGER NOT NULL, results TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO review_exams VALUES (?, ?, ?, 0, '{}')",
                   (exam_id, sha, key))
        frozen, _ = _load(db, exam_id, sha)
        if frozen != labels:
            raise ValueError("changed key")


def _load(db, exam_id, sha):
    _check(exam_id, sha)
    row = db.execute("""SELECT labels, results FROM review_exams
                        WHERE id=? AND sha=? AND cancelled=0""", (exam_id, sha)).fetchone()
    if row is None:
        raise ValueError("unknown, stale or cancelled exam")
    return json.loads(row[0]), json.loads(row[1])


def record(db, exam_id, sha, item_id, verdict, units):
    """One final decision per item. Include costs of all attempts, even failures.

    None means no usable verdict. Return False for an identical replay.
    """
    if (not _id(item_id) or (verdict is not None and type(verdict) is not bool)
            or type(units) is not int or not 0 <= units <= 2**63 - 1):
        raise ValueError("invalid observation")
    with _transaction(db):
        labels, results = _load(db, exam_id, sha)
        if item_id not in labels:
            raise ValueError("unassigned item")
        if item_id in results:
            if results[item_id] != [verdict, units]:
                raise ValueError("conflicting observation")
            return False
        results[item_id] = [verdict, units]
        db.execute("UPDATE review_exams SET results=? WHERE id=?",
                   (json.dumps(results), exam_id))
        return True


def cancel(db, exam_id, sha):
    """Retire the exam permanently. Late replies cannot restore it."""
    _check(exam_id, sha)
    with _transaction(db):
        if not db.execute("SELECT 1 FROM review_exams WHERE id=? AND sha=? AND cancelled=0",
                          (exam_id, sha)).fetchone():
            return False
        labels, results = _load(db, exam_id, sha)
        if labels.keys() == results.keys():
            return False
        return db.execute("""UPDATE review_exams SET cancelled=1
                             WHERE id=? AND sha=? AND cancelled=0""", (exam_id, sha)).rowcount == 1


def score(db, exam_id, sha):
    """Release aggregate metrics only after all decisions have been frozen."""
    labels, results = _load(db, exam_id, sha)
    if labels.keys() != results.keys():
        raise ValueError("incomplete exam")
    correct = misses = false_rejections = unavailable = units = 0
    for item, (accepted, cost) in results.items():
        units += cost
        if accepted is None:
            unavailable += 1
        elif accepted is labels[item]:
            correct += 1
        elif accepted:
            misses += 1
        else:
            false_rejections += 1
    return dict(total=len(labels), correct=correct, misses=misses,
                false_rejections=false_rejections, unavailable=unavailable,
                units=units, units_per_success=units / correct if correct else None)
