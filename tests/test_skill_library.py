import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pilots.skill_library import CONTROLS, Library, TASK


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"skills.db"
        self.lib = Library(self.path)
        self.lib.register(TASK,1,CONTROLS)

    def test_transfer_without_learning_or_storing_data(self):
        with patch("pilots.skill_library.candidate", side_effect=AssertionError):
            for job,x,y in (("sound","Studio: Master.V4.AAC","master.v4"),
                            ("print","A:Flyer: Back.12.PDF","flyer: back.12")):
                self.assertEqual(Library(self.path).apply(TASK,1,job,CONTROLS,x),y)
                self.assertNotIn(x.encode(),self.path.read_bytes())

    def test_revocation_across_connections(self):
        other = Library(self.path)
        other.register(TASK,2,CONTROLS)
        other.revoke(TASK,1)
        for lib in (self.lib,Library(self.path)):
            for job in CONTROLS:
                with self.assertRaises(LookupError):
                    lib.apply(TASK,1,job,CONTROLS,"X:Y")
                self.assertEqual(lib.apply(TASK,2,job,CONTROLS,"X:Y"),"y")
        with self.assertRaises(sqlite3.IntegrityError):
            self.lib.register(TASK,1,CONTROLS)

    def test_contract(self):
        for task,v,job,c in (("other",1,"sound",CONTROLS),(TASK,True,"sound",CONTROLS),
                             (TASK,2,"print",CONTROLS),(TASK,1,"print",dict(CONTROLS,print=())),
                             (TASK,1,"unknown",CONTROLS)):
            with self.assertRaises((ValueError,LookupError)):
                self.lib.apply(task,v,job,c,"A:B")
        with sqlite3.connect(self.path) as db:
            db.execute("""UPDATE skills SET program='["lower"]'""")
        with self.assertRaises(ValueError):
            self.lib.apply(TASK,1,"print",CONTROLS,"A:B")
