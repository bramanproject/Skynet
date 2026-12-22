import json
from pathlib import Path
import unittest

import audit_source
from skynet_runtime import audit


class ApprovedDocument(unittest.TestCase):
    def test_owner_source_matches_whole_plan(self):
        src = audit.PLAN["source"]
        self.assertTrue(src["approved"])
        self.assertEqual(src["scope"], "full")
        self.assertEqual(src["sha256"],audit_source.DIGEST)
        self.assertEqual(audit_source.ROOT/src["file"],audit_source.ORIGINAL)
        md, steps, first, outcomes, tables = audit_source.extract()
        self.assertEqual(md,(audit_source.ROOT/src["text"]).read_text(encoding="utf-8"))
        self.assertEqual(sum(l.startswith("## ") for l in md.splitlines()),11)
        self.assertEqual(len(tables),18)
        self.assertEqual(sum(map(len,tables)),181)
        self.assertEqual(steps, audit.STEPS)
        self.assertEqual(first, audit.PLAN["first"])
        self.assertEqual(outcomes, [s["outcome"] for s in audit.PLAN["stages"]])
        weights = next(t for t in tables if t[0][1]=="Доля ресурсов")
        self.assertEqual([int(row[1][:-1]) for row in weights[1:]],list(audit.PLAN["weights"].values()))
        agenda=json.loads(Path(audit.__file__).with_name("owner_agenda.json").read_text())
        self.assertEqual([t.get("audit") for t in agenda["tasks"] if t["id"]==audit.ROOT],
                         [audit.PLAN["version"]])
