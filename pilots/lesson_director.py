"""Stage 2 #54. Rebuild a lesson from ordered, verified test observations.
The caller owns the journal and exam identities. Results grant no permissions.
"""
from dataclasses import dataclass
import re

LESSONS = {
    "type": "Отличить значение от подмены типа при сравнении",
    "stale": "Отклонить устаревшее подтверждение после изменения версии",
    "repeat": "Распознать повторную доставку после потери ответа",
}
THRESHOLD = 2
TARGET = 3


@dataclass(frozen=True)
class Lesson:
    category: str
    exercise: str
    failures: int
    consecutive: int
    target: int = TARGET


def choose(events):
    """One result per independent case. Duplicate delivery never advances a lesson."""
    seen = {}
    failures = dict.fromkeys(LESSONS, 0)
    streak = dict.fromkeys(LESSONS, 0)
    for case, cause, passed in events:
        if (type(case) is not str or not re.fullmatch("[a-z0-9_-]{1,64}",case)
                or type(cause) is not str or cause not in LESSONS or type(passed) is not bool):
            raise ValueError("Unverified observation")
        if case in seen:
            if seen[case] != (cause,passed):
                raise ValueError("Conflicting observation")
            continue
        seen[case] = (cause,passed)
        if not passed:
            failures[cause] += 1
            streak[cause] = 0
        elif failures[cause]:
            streak[cause] += 1
            if streak[cause] >= TARGET:
                failures[cause] = streak[cause] = 0
    key = max(LESSONS, key=failures.get)
    if failures[key] < THRESHOLD:
        return None
    return Lesson(key,LESSONS[key],failures[key],streak[key])
