"""Offline assignment for a draft and its critique. No prompts or model calls."""
from dataclasses import dataclass

from .route_trial import Task, compare


@dataclass(frozen=True)
class Pair:
    author: int
    reviewer: int
    draft_units: int
    review_units: int


def _review_task(draft, critique):
    return Task(critique.level, draft.prompt + draft.reply + critique.prompt,
                critique.reply)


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

    review = _review_task(draft, critique)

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


@dataclass(frozen=True)
class ReviewPlan:
    author: int
    reviewer: int
    used_units: int
    review_units: int


def plan_review(draft, critique, profiles, families, allowance, failed, *, cancelled=False):
    """Replay the original trial snapshot with ordered failed reviewer slots.

    Keep the draft. Count each failure at its full reservation, never retry
    the failed slot, and only suggest a reviewer outside the author's family.
    The input roster, estimates and allowance must be the original ones.
    No dispatch, actual usage accounting or persistent state.
    """
    if type(cancelled) is not bool or type(failed) is not tuple or len(failed) > 64:
        raise ValueError("Invalid trial history")
    pair = select_pair(draft, critique, profiles, families, allowance)
    if pair is None:
        if failed:
            raise ValueError("No initial assignment")
        return None

    review = _review_task(draft, critique)
    remaining = [p for p in profiles if families[p.slot] != families[pair.author]]
    used = pair.draft_units
    slot, units = pair.reviewer, pair.review_units
    for previous in failed:
        if type(previous) is not int or previous != slot:
            raise ValueError("Failure does not match planned reviewer")
        used += units
        remaining = [p for p in remaining if p.slot != previous]
        choice = compare(review, remaining, allowance - used)
        slot, units = choice.slot, choice.units
    if cancelled or slot is None:
        return None
    return ReviewPlan(pair.author, slot, used, units)
