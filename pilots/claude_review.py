"""Offline boundary for the trusted Railway connector. No service credentials in Git."""
from .local_reviewer import _parse
from .review_dispatch import dispatch
from .review_pair import ReviewPlan

MODEL = "claude-sonnet-5-6"
RULE = ("Python predicate returns True to reject a bad CI run number. Phase is a known "
        "string. In review phase require a strictly positive built-in int. In every "
        "other phase require the built-in int zero. Evaluate each predicate.")
ITEMS = {"old": "type(run) is not int",
         "new": 'type(run) is not int or (run <= 0 if phase == "review" else run != 0)'}


def request(packet):
    """Only the fixed synthetic exercise may be submitted here."""
    if (set(packet) != {"id", "criterion", "artifacts"} or packet["criterion"] != RULE
            or sorted(packet["artifacts"].values()) != sorted(ITEMS.values())):
        raise ValueError("Unexpected exercise")
    return dict(data=packet, dedupeKey="blind-" + packet["id"])


def examine(db, sha, current_sha, send, *, lookup=None, recover=None):
    receipt = dispatch(db, sha, RULE, ITEMS, ReviewPlan(1, 2, 0, 0),
                       {1: "gpt", 2: MODEL}, send=send, lookup=lookup,
                       current_sha=current_sha, recover=recover)
    if current_sha() != sha:
        raise ValueError("Revision moved")
    return receipt, receipt["status"] == "reviewed" and receipt["decisions"] == {
        "old": False, "new": True}


def observation(run, task, automation_id, run_id, packet):
    """Accept only authenticated API records, never facts supplied by the model."""
    if (run["id"] != run_id or run["automationId"] != automation_id
            or run["status"] != "COMPLETED" or task["status"] != "completed"
            or not run["cloudAgentTaskId"] or run["cloudAgentTaskId"] != task["taskId"]
            or run["cloudAgentId"] != task["cloudAgentId"] or run["sessionId"] != task["sessionId"]
            or run["snapshot"]["railwayAccess"] != "NONE" or run["snapshot"]["data"] != packet
            or task["metadata"]["automationRunId"] != run_id
            or task["metadata"]["automationId"] != automation_id or task["model"] != MODEL
            or run.get("error") or task.get("error")):
        raise ValueError("Unconfirmed independent review")
    text = run["resultText"]
    if type(text) is not str or len(text) > 8192 or text != task["text"]:
        raise ValueError("Conflicting results")
    reply = _parse(text)
    if type(reply) is not dict or reply.get("id") != packet["id"]:
        raise ValueError("Wrong ticket")
    return MODEL, reply


class RailwayReviewer:
    """Trusted connector writes each idempotent request and looks up its run by ticket.

    submit receives only the anonymous packet and a stable deduplication key.
    fetch returns the persisted (run id, original packet, run record, task record)
    or None while the run is not complete. Neither callback receives Git access.
    """
    def __init__(self, automation_id, submit, fetch):
        self.automation_id = automation_id
        self.submit = submit
        self.fetch = fetch

    def send(self, packet):
        self.submit(dict(data=packet, dedupeKey="blind-" + packet["id"]))
        return self.lookup(packet["id"])

    def lookup(self, ticket):
        result = self.fetch(ticket)
        if result is None:
            return None
        run_id, packet, run, task = result
        if packet["id"] != ticket:
            raise ValueError("Different review")
        return observation(run, task, self.automation_id, run_id, packet)
