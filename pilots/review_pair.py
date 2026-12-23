"""Offline assignment for a draft and its critique. No prompts or model calls."""
from dataclasses import dataclass

from .route_trial import Task, compare


@dataclass(frozen=True)
class Pair:
    author: int
    reviewer: int
    draft_units: int
    review_units: int


def select_pair(draft, critique, profiles, families, allowance):
    """Minimize combined fictional units across distinct model families.

    critique.prompt counts review instructions only. The reviewer must also
    fit the original task and the entire reserved draft. Token estimates use
    a common unit in this simulation. Families are explicit numeric labels,
    not proof of actual model independence. None means no feasible pair.
    """
    if type(profiles) not in (tuple, list) or len(profiles) > 64:
        raise ValueError("Invalid trial roster")
    # Validate the original tasks, allowance and all slots before arithmetic.
    compare(draft, profiles, allowance)
    compare(critique, (), allowance)
    if (type(families) is not dict or len(families) != len(profiles)
            or any(type(k) is not int or type(v) is not int or v < 1
                   for k, v in families.items())
            or any(p.slot not in families for p in profiles)):
        raise ValueError("Expected one family per slot")

    review = Task(critique.level, draft.prompt + draft.reply + critique.prompt,
                  critique.reply)

    def options(task):
        for profile in profiles:
            result = compare(task, (profile,), allowance)
            if result.slot is not None:
                yield profile, result.units

    reviewers = list(options(review))
    best = None
    pair = None
    for author, first in options(draft):
        for critic, second in reviewers:
            if families[author.slot] == families[critic.slot] or first + second > allowance:
                continue
            rank = (first + second, author.level, critic.level, author.slot, critic.slot)
            if best is None or rank < best:
                best = rank
                pair = Pair(author.slot, critic.slot, first, second)
    return pair
