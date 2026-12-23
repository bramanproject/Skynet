"""Offline comparison of an order estimate and a synthetic work snapshot.

All amounts are integer kopecks, time is in minutes, 100 basis points = 1%.
Received is gross before fees and refunds. Neither input establishes payment.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Estimate:
    order: int
    minutes: int
    available: int
    price: int
    hourly: int
    extras: int
    fee_bps: int


@dataclass(frozen=True)
class Observed:
    order: int
    minutes: int
    hourly: Optional[int]
    extras: Optional[int]
    fee: Optional[int]
    received: Optional[int]
    refunded: Optional[int]


def _check(value, minimum=0, maximum=99_999_999_999):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid snapshot field")


def _summary(row, available, fee, proceeds):
    # Round each nonnegative component half up, as in the one-order estimate.
    labour = None if row.hourly is None else (row.hourly * row.minutes + 30) // 60
    cost = None if None in (labour, fee, row.extras) else labour + fee + row.extras
    net = None if cost is None or proceeds is None else proceeds - cost
    return dict(minutes=row.minutes, spare=available - row.minutes, labour=labour,
                extras=row.extras, fee=fee, cost=cost, proceeds=proceeds, net=net)


def compare(plan: Estimate, work: Observed):
    """Observed minus planned. Spare time uses the same original time budget."""
    if type(plan) is not Estimate or type(work) is not Observed:
        raise ValueError("Two matching snapshots required")
    _check(plan.order, 1, 999_999_999_999_999)
    _check(work.order, 1, 999_999_999_999_999)
    if plan.order != work.order:
        raise ValueError("Different orders")
    _check(plan.minutes, 1, 999999)
    _check(plan.available, 0, 999999)
    _check(work.minutes, 0, 999999)
    _check(plan.price, 1)
    _check(plan.hourly)
    _check(plan.extras)
    _check(plan.fee_bps, 0, 10000)
    for value in (work.hourly, work.extras, work.fee, work.received, work.refunded):
        if value is not None:
            _check(value)

    proceeds = None
    if work.received is not None and work.refunded is not None:
        if work.refunded > work.received:
            raise ValueError("Refund exceeds receipts")
        proceeds = work.received - work.refunded
    fee = (plan.price * plan.fee_bps + 5000) // 10000
    estimate = _summary(plan, plan.available, fee, plan.price)
    observed = _summary(work, plan.available, work.fee, proceeds)
    delta = {key: None if value is None else value - estimate[key]
             for key, value in observed.items()}
    return dict(estimate=estimate, observed=observed, delta=delta)
