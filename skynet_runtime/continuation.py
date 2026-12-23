"""Generate reproducible regression cases from synthetic clocks, without executing source."""
import ast
from pathlib import Path
from . import media_sync

BRANCH = "director/clock-edits-v1"
DRAFT = "engineering:clock-edits-v1"
PATH = "tests/test_generated_clock_edits.py"
TITLE = "Director · verify clock changes across independently rounded edits"
BODY = "media-20261221. Synthetic timestamp tests only. Compare clean clips with a wrong-rate control after a cut."


def generate():
    # Keep the shortest negative control for each rate. Both clips must work
    # independently, and the joined result must retain the cut and reject
    # an incorrect claim. Expected values are independent of the detector.
    cases = []
    for rate in (24, 25, 30, 60, 120, 144, 180, 240, 24000/1001, 30000/1001, 60000/1001):
        for size in range(4, 97):
            left = [round(.25 + i*1000/rate) for i in range(size)]
            right = [round(.75 + i*1000/rate) for i in range(size+3)]
            gap = round(10000/rate)
            frames = left + [left[-1] + gap + t for t in right]
            nominal = rate * .96
            # 1 ms uncertainty and 2% tolerance per uninterrupted run.
            expected = (len(right)-1) * 1000 / nominal
            if abs(right[-1]-right[0]-expected) <= .02 * expected + 1:
                continue
            for fps, wrong in ((rate, False), (nominal, True)):
                result = media_sync.measure(frames, [1], [1], fps)
                if result["wrong_rate"] != wrong or result["gaps"] != [size]:
                    raise ValueError("clock control")
            cases.append((rate, size, gap))
            break
        else:
            raise ValueError("insufficient control")
    source = """import unittest
from skynet_runtime.media_sync import measure


class ClockEditControls(unittest.TestCase):
    def test_independent_segments_and_negative_control(self):
        cases = [
""" + "".join("            " + repr(row) + ",\n" for row in cases) + """        ]
        for rate, size, gap in cases:
            left = [round(.25 + i*1000/rate) for i in range(size)]
            right = [round(.75 + i*1000/rate) for i in range(size+3)]
            track = left + [left[-1] + gap + t for t in right]
            for fps, wrong in ((rate, False), (rate*.96, True)):
                with self.subTest(rate=rate, nominal=fps):
                    result = measure(track, [1], [1], fps)
                    self.assertEqual(result["gaps"], [size])
                    self.assertEqual(result["wrong_rate"], wrong)
"""
    ast.parse(source)
    return {PATH: source}


def installed():
    target = Path(__file__).resolve().parents[1] / PATH
    return target.is_file() and target.read_bytes() == generate()[PATH].encode()


def next_work(plan, steps, supported):
    """Expose the next unresolved work to the independent developer, never raw instructions."""
    from . import agenda, owner_plan, plan_checks
    rows = owner_plan.ordered(plan)
    # The migration restore drill has its own handler and proof. It must not
    # displace the next development brief or be counted as completed here.
    restores = {key for key, row in plan_checks.eligible(plan).items()
                if row["operation"] == "restore-check"}
    done = {t["id"] for t in owner_plan.visible_tasks(plan) if t["status"] == "done"}
    waiting = missing = 0
    choices = []
    for task in rows:
        if "after" in task and (not isinstance(task["after"], str) or task["after"] not in done):
            waiting += 1
            continue
        if task["id"] not in supported and task["id"] not in restores:
            missing += 1
            section = task.get("section")
            if not isinstance(section, str) or section not in agenda.SECTIONS:
                section = "owner"
            choices.append(("handler", section))
    blocked = [s for s in steps if s["state"] == "blocked"]
    if blocked:
        action, area = "repair", blocked[0]["code"]
    elif choices:
        action, area = choices[0]
    elif any(s["state"] in ("new", "running", "retry") for s in steps):
        action, area = "execute", "engineer"
    elif any(s["code"] in ("report_controls", "handoff") and s["state"] == "done" for s in steps):
        action, area = "review", "git"
    elif rows and not waiting:
        action, area = "extend", "engineer"
    else:
        action, area = "wait", "owner"
    return dict(action=action, area=area, waiting=waiting, unsupported=missing)
