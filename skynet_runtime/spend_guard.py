"""Service-wide admission limits. Always called inside the reservation transaction."""
from decimal import Decimal, ROUND_CEILING

DAILY = {"fast": 350000, "expert": 150000}
MONTHLY = 15000000


def micros(cost):
    value = Decimal(str(cost)) * 1000000
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid cost")
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def fits(db, day, lane, cost):
    if not db.in_transaction or lane not in DAILY:
        raise ValueError("Missing admission transaction or unknown model class")
    charge = micros(cost)
    month = today = category = charge
    # Unclassified history counts against the total and the ordinary lane.
    for table in ("usage", "model_reservations"):
        rows = db.execute(f"""
            SELECT u.day, u.estimated_usd, s.value FROM {table} AS u
            LEFT JOIN settings s ON s.key=? || u.id WHERE u.day LIKE ?
        """, ("model-class:"+table+":", day[:7]+"-%"))
        for date, amount, label in rows:
            value = micros(amount)
            month += value
            if date == day:
                today += value
                if (label or "fast") == lane:
                    category += value
    return 0 < charge and today <= 500000 and month <= MONTHLY and category <= DAILY[lane]


def mark(db, reservation, lane):
    if lane == "expert":
        db.execute("INSERT INTO settings VALUES(?,?)",
                   ("model-class:model_reservations:"+str(reservation), lane))


def settle(db, reservation, usage=None):
    key = "model-class:model_reservations:"+str(reservation)
    if usage is None:
        db.execute("DELETE FROM settings WHERE key=?", (key,))
    else:
        db.execute("UPDATE settings SET key=? WHERE key=?", ("model-class:usage:"+str(usage),key))
