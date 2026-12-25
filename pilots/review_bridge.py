"""Trusted local side of the connector runner. Input is data, never instructions."""
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

from .claude_review import RailwayReviewer, MODEL
from .repair_tree import stage
from .repair_scan import _git
from .review_pair import ReviewPlan
from .review_dispatch import dispatch
from .text_exam import exam
from .skill_library import LOOKUP


def guard_exam(db,sha,current,reviewer,backup,tree):
    """For the reviewed bootstrap only, independently rebuild all store.py edits."""
    if not all(re.fullmatch("[0-9a-f]{40}", x) for x in (backup,tree)):
        raise ValueError("Missing verified trees")
    result = stage(".",backup)
    def blob(t):
        return _git(".", "rev-parse", "--verify", t+":skynet_runtime/store.py")
    if result.count != 3 or blob(result.tree) != blob(tree) or blob(backup) == blob(tree):
        raise ValueError("Store changes are not reproducible")
    items = {k:"\n".join(pair[i] for pair in result.pairs)
             for i,k in enumerate(("before","after"))}
    rule = ("Every line is a Python predicate returning True to reject invalid inputs. "
            "Accept positive integers within any given cap. Booleans are invalid. Check every line.")
    reply = dispatch(db,sha,rule,items,ReviewPlan(1,2,0,0),{1:"skynet",2:MODEL},
                     send=reviewer.send,lookup=reviewer.lookup,current_sha=current)
    passed = reply["decisions"] == {"before":False,"after":True}
    return reply, "guards" if passed else None


def exchange(folder, sha, current, automation, kind="text", backup="", tree="", *, receipt=None):
    if not re.fullmatch("[0-9a-f]{40}",sha) or sha != current:
        raise ValueError("Expected current revision")
    if kind not in ("text","guards","skills"):
        raise ValueError("Unknown exam")
    folder = Path(folder)/kind
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    # Separate durable outbox. A runner must preserve this directory across restarts.
    with sqlite3.connect(folder/"outbox.sqlite") as queue:
        queue.execute("CREATE TABLE IF NOT EXISTS packets(ticket TEXT PRIMARY KEY, data TEXT)")
        def send(payload):
            with queue:
                queue.execute("INSERT INTO packets VALUES(?,?)",
                              (payload["data"]["id"],json.dumps(payload)))
        def get(ticket):
            row = queue.execute("SELECT data FROM packets WHERE ticket=?",(ticket,)).fetchone()
            if not row:
                raise ValueError("Lost outbox. Reconcile before another submission")
            return json.loads(row[0])
        def fetch(ticket):
            if receipt is None:
                return None
            return receipt["runId"],get(ticket)["data"],receipt["run"],receipt["task"]
        reviewer = RailwayReviewer(automation,send,fetch)
        db = sqlite3.connect(folder/"review.sqlite")
        try:
            if kind == "skills":
                rule = ("SQLite. Return the program only for the requested task, exact version "
                        "and control pin, and only with revoked equal to zero. "
                        "Three bound values are task, version, pin. Both 0 and 1 occur.")
                items = {"a":LOOKUP, "b":LOOKUP.replace(" AND revoked=0","")}
                result = dispatch(db,sha,rule,items,ReviewPlan(1,2,0,0),{1:"skynet",2:MODEL},
                                  send=reviewer.send,lookup=reviewer.lookup,current_sha=lambda:current)
                program = "skills" if result["decisions"] == {"a":True,"b":False} else None
            elif kind == "guards":
                result, program = guard_exam(db,sha,lambda:current,reviewer,backup,tree)
            else:
                result, program = exam(db,sha,lambda:current,reviewer)
            if result["status"] == "pending":
                payload = get(result["id"])
                payload["dedupeKey"] = "skynet-"+kind+"-v1-"+sha
                return {"status":"pending","request":payload}
            return {"status":result["status"],"program":program}
        finally:
            db.close()


if __name__ == "__main__":
    os.umask(0o077)
    print(json.dumps(exchange(*sys.argv[1:], receipt=json.load(sys.stdin))))
