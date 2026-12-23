"""Offline single-lot demo. No Telegram, payments, or real participant data."""
import time
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Receipt:
    status: str
    price: int
    deadline: int


class Auction:
    def __init__(self, opening, step, deadline, approved, clock=time.time):
        if any(type(x) is not int or x <= 0 for x in (opening, step, deadline)):
            raise ValueError("Positive integer amounts and deadline required")
        self.approved = frozenset(approved)
        if any(type(uid) is not int or uid <= 0 for uid in self.approved):
            raise ValueError("Invalid participant")
        self.price, self.step, self.deadline = opening, step, deadline
        self.leader = None
        self._clock = clock
        self._lock = Lock()
        self._receipts = {}

    def bid(self, request, user, amount):
        if type(request) is not str or not 1 <= len(request) <= 100:
            raise ValueError("Invalid request")
        if type(user) is not int or user not in self.approved:
            raise PermissionError("Participant not approved")
        if type(amount) is not int or amount <= 0:
            raise ValueError("Expected positive whole rubles")
        with self._lock:
            key = user, request
            if key in self._receipts:
                old_amount, receipt = self._receipts[key]
                if old_amount != amount:
                    raise ValueError("Request already used with another amount")
                return receipt
            now = self._clock()
            if now >= self.deadline:
                status = "closed"
            elif amount < self.price + self.step:
                status = "too_low"
            else:
                self.price, self.leader = amount, user
                status = "accepted"
                if self.deadline - now <= 60:
                    self.deadline += 60
            receipt = Receipt(status, self.price, self.deadline)
            self._receipts[key] = amount, receipt
            return receipt

    def winner(self):
        with self._lock:
            if self._clock() < self.deadline:
                raise RuntimeError("Auction still open")
            return self.leader


if __name__ == "__main__":
    now = 0
    lot = Auction(500000, 5000, 600, [1, 2], lambda: now)
    for now, identifier, uid, amount in [(100,"a",1,505000), (575,"b",2,520000),
                                         (576,"b",2,520000), (580,"c",1,521000),
                                         (660,"d",1,530000)]:
        print(now, uid, amount, lot.bid(identifier, uid, amount))
    print("Победитель", lot.winner(), "Цена", lot.price)
