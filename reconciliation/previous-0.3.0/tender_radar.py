"""SKYNET Tender Radar: local prototype for ranking public procurement opportunities.
No network calls, no submissions, no personal data, no payments.
Python 3.9+.
"""
import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence

REQUIRED = ("id", "title", "customer", "price", "deadline", "url", "description")

@dataclass
class Match:
    row: dict
    score: int
    hits: List[str]


def load_rows(path: Path) -> List[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != REQUIRED:
            raise ValueError("CSV must have columns: " + ",".join(REQUIRED))
        rows = []
        seen = {}
        for n, row in enumerate(reader, 2):
            key = (row.get("id") or "").strip()
            if not key:
                raise ValueError(f"Empty id in row {n}")
            normalized = {k: (v or "").strip() for k, v in row.items()}
            if key in seen and seen[key] != normalized:
                raise ValueError(f"Conflicting duplicate id {key} in row {n}")
            if key not in seen:
                seen[key] = normalized
                rows.append(normalized)
        return rows


def rank(rows: Sequence[dict], keywords: Sequence[str], excluded: Sequence[str] = ()) -> List[Match]:
    keys = [k.strip().lower() for k in keywords if k.strip()]
    banned = [k.strip().lower() for k in excluded if k.strip()]
    if not keys:
        raise ValueError("At least one positive keyword is required")
    result = []
    for row in rows:
        text = " ".join(row.get(k, "") for k in ("title", "description", "customer")).lower()
        if any(term in text for term in banned):
            continue
        hits = [term for term in keys if term in text]
        if hits:
            # Title hits carry more weight than description/customer hits.
            title = row.get("title", "").lower()
            score = sum(3 if term in title else 1 for term in hits)
            result.append(Match(row=row, score=score, hits=hits))
    return sorted(result, key=lambda x: (-x.score, x.row.get("deadline", ""), x.row.get("id", "")))


def render(matches: Sequence[Match], source_name: str = "CSV export") -> str:
    lines = ["# SKYNET Tender Radar — dry-run digest", "", f"Source: {source_name}",
             f"Relevant records: {len(matches)}", "", "No bids, messages, payments or external actions were made.", ""]
    if not matches:
        lines.append("No matches. This is not proof that no suitable tenders exist; review keywords and source coverage.")
    for item in matches:
        r = item.row
        lines += [f"## {r['title']}", f"- Relevance score: {item.score}",
                  f"- Matched terms: {', '.join(item.hits)}", f"- Customer: {r['customer'] or 'not stated'}",
                  f"- Price: {r['price'] or 'not stated'}", f"- Deadline: {r['deadline'] or 'not stated'}",
                  f"- Link: {r['url'] or 'not supplied'}", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--keywords", required=True, help="Comma-separated positive terms")
    p.add_argument("--exclude", default="", help="Comma-separated exclusion terms")
    p.add_argument("--out", type=Path, default=Path("tender_digest.md"))
    a = p.parse_args()
    matches = rank(load_rows(a.csv), a.keywords.split(","), a.exclude.split(","))
    a.out.write_text(render(matches, a.csv.name), encoding="utf-8")
    print(f"Dry run complete: {len(matches)} matches -> {a.out}")

if __name__ == "__main__":
    main()
