"""Stage 2 #53. Compare a curated SQLite documentation claim to an offline replay.

A trusted reader supplies a fact, not SQL or page content. No URL is fetched.
"""
from dataclasses import dataclass
import sqlite3

SOURCE = "https://www.sqlite.org/pragma.html#pragma_table_xinfo"


@dataclass(frozen=True)
class Claim:
    source: str
    reviewed: str
    ordinary: int
    generated: tuple
    omitted_by_info: bool


REFERENCE = Claim(SOURCE, "2026-12-25", 0, (2, 3), True)


def probe(claim):
    if (type(claim) is not Claim or type(claim.source) is not str or claim.source != SOURCE
            or type(claim.reviewed) is not str or claim.reviewed != REFERENCE.reviewed or type(claim.ordinary) is not int
            or type(claim.generated) is not tuple or len(claim.generated) != 2
            or any(type(n) is not int for n in claim.generated)
            or type(claim.omitted_by_info) is not bool):
        raise ValueError("Unsupported evidence")
    db = sqlite3.connect(":memory:")
    try:
        db.execute("""CREATE TABLE sample(
            title TEXT, short TEXT AS (substr(title,1,3)) VIRTUAL,
            size INTEGER AS (length(title)) STORED)""")
        old = tuple(row[1] for row in db.execute("PRAGMA table_info(sample)"))
        full = tuple((r[1],r[6]) for r in db.execute("PRAGMA table_xinfo(sample)"))
        expected = (("title",claim.ordinary),("short",claim.generated[0]),("size",claim.generated[1]))
        ok = (old == ("title",) and claim.omitted_by_info and full == expected)
        return dict(verified=ok, source=SOURCE, reviewed=claim.reviewed,
                    runtime=sqlite3.sqlite_version, baseline=len(old), observed=full)
    finally:
        db.close()
