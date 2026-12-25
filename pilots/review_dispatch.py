"""Audit 48. One blind delivery per assignment, using a dedicated SQLite file.

The trusted controller screens material, verifies current Git inputs, chooses an
independently authenticated transport and enforces permissions and spend. This
module has no provider credentials, repository writer or execution authority.
Keep the database across restarts. If it is lost, reconcile externally before
creating another assignment. Use a dedicated connection for each worker.
"""
import json

from . import blind_critique as critique
from .local_reviewer import LocalReviewer
from .review_pair import ReviewPlan


def _reserve(db, binding):
    """Enroll before creating the blind ticket. Never replace a missing claim."""
    critique._check_connection(db)
    if not db.execute("PRAGMA database_list").fetchone()[2]:
        raise ValueError("Expected a persistent review database")
    with db:
        db.execute("BEGIN IMMEDIATE")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables - {"review_sends", "critiques"}:
            raise ValueError("Expected a dedicated review database")
        db.execute("""CREATE TABLE IF NOT EXISTS review_sends(
            binding TEXT PRIMARY KEY, id TEXT UNIQUE, decisions TEXT, stamp TEXT)""")
        row = db.execute("SELECT id FROM review_sends WHERE binding=?", (binding,)).fetchone()
        if row:
            return row[0]
        if "critiques" in tables and db.execute(
                "SELECT 1 FROM critiques WHERE binding=?", (binding,)).fetchone():
            raise ValueError("Missing dispatch record")
        db.execute("INSERT INTO review_sends(binding) VALUES (?)", (binding,))
    return None


def _state(db, binding, uid, items):
    row = db.execute("""SELECT c.mapping,c.receipt,s.decisions,s.stamp
        FROM review_sends s JOIN critiques c ON c.id=s.id AND c.binding=s.binding
        WHERE s.binding=? AND s.id=?""", (binding, uid)).fetchone()
    if not row:
        raise ValueError("Missing review state")
    mapping, receipt, saved, stamp = row
    critique._recover(uid, binding, mapping, items)
    if saved is not None or stamp is not None:
        if (not receipt or receipt == "cancelled" or not saved
                or stamp != critique._digest([binding, uid, receipt, saved])):
            raise ValueError("Damaged review result")
        return dict(id=uid, status="reviewed", decisions=json.loads(saved))
    # A crash between finish and caching its flags also requires lookup only.
    status = "cancelled" if receipt == "cancelled" else "pending"
    return dict(id=uid, status=status, decisions=None)


def dispatch(db, sha, criterion, items, plan: ReviewPlan, identities, *,
             send, lookup=None, cancelled=False, current_sha=None, recover=None):
    """Claim before send(packet). On replay call only lookup(ticket_id).

    Both callbacks return None while pending, or (authenticated_reviewer, reply).
    Use packet['id'] for provider idempotency. Never retry submission on transport
    failure, even after restart. Reconcile with a read-only lookup using the same
    arguments. Cancellation closes the local ticket, not an in-flight provider
    call. A new assignment needs a separate controller decision. A reviewed
    result is an opinion, not permission to merge, deploy or execute.

    Pending tickets carry recovery="lookup_only". A bound LocalReviewer.send
    validates the packet offline before claiming it and has no native lookup.
    Its uncertain outcome carries recovery="blocked_no_lookup" unless a separate
    lookup is supplied. Never poll by submitting the packet again.
    """
    if (not callable(send) or (lookup is not None and not callable(lookup))
            or (current_sha is not None and not callable(current_sha))
            or type(cancelled) is not bool):
        raise ValueError("Invalid transport or cancellation")
    binding = critique._binding(sha, criterion, items, plan, identities)
    args = (sha, criterion, items.copy(), plan, identities.copy())
    adapter = getattr(send, "__self__", None)
    local = isinstance(adapter, LocalReviewer)

    def check():
        if not cancelled and current_sha is not None and current_sha() != sha:
            raise ValueError("Stale review revision")

    check()
    if recover is not None:
        # Recovery is lookup-only, even if the worker lost its entire journal.
        critique._check_connection(db)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_sends'").fetchone():
            raise ValueError("Missing delivery journal")
        row = db.execute("SELECT id FROM review_sends WHERE binding=?", (binding,)).fetchone()
        if type(recover) is not str or not row or not row[0] or row[0] != recover:
            raise ValueError("Unknown recovery ticket")
        uid = recover
    else:
        uid = _reserve(db, binding)
    claimed = False
    if uid is None:
        try:
            packet = critique.begin(db, *args)
        except ValueError:
            # Another worker may have completed while this one was starting.
            uid = _reserve(db, binding)
            if uid is None:
                raise
        else:
            uid = packet["id"]
            if local and not cancelled:
                adapter.preflight(packet)
            # A rejected preflight has not reached the transport. Keep the
            # original blind ticket, but leave the send unclaimed on failure.
            check()
            with db:
                claimed = db.execute("""UPDATE review_sends SET id=?
                    WHERE binding=? AND id IS NULL""", (uid, binding)).rowcount == 1

    if cancelled:
        critique.stop(db, uid)
    elif not claimed:
        check()

    def state():
        result = _state(db, binding, uid, args[2])
        if result["status"] == "pending":
            result["recovery"] = "blocked_no_lookup" if local and lookup is None else "lookup_only"
        return result

    # A live SHA check can block while another worker cancels this ticket.
    result = state()
    if result["status"] != "pending" or cancelled or (not claimed and lookup is None):
        return result
    try:
        observation = send(packet) if claimed else lookup(uid)
    except (TimeoutError, ConnectionError):
        observation = None
    check()
    result = state()
    if observation is None or result["status"] == "cancelled":
        return result
    if (type(observation) is not tuple or len(observation) != 2
            or type(observation[0]) is not str or type(observation[1]) is not dict
            or observation[1].get("id") != uid):
        raise ValueError("Expected an authenticated observation for this ticket")
    reviewer, reply = observation
    decisions = critique.finish(db, *args, reviewer=reviewer, reply=reply)
    receipt = critique._digest(reply)
    saved = json.dumps(decisions, sort_keys=True)
    stamp = critique._digest([binding, uid, receipt, saved])
    with db:
        db.execute("""UPDATE review_sends SET decisions=?,stamp=?
            WHERE binding=? AND id=? AND decisions IS NULL AND stamp IS NULL""",
                   (saved, stamp, binding, uid))
    return state()
