from tempfile import TemporaryDirectory
import subprocess
from pathlib import Path
import unittest
from pilots.change_workspace import prepare
from skynet_runtime.capability_gap import review


class Isolation(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.git("init","-b","work")
        self.git("commit","--allow-empty","-m","base")
        self.sha=self.git("rev-parse","HEAD")
        self.spec=review()["mapping"]

    def git(self,*args):
        return subprocess.check_output(["git","-c","user.name=local","-c",
                 "user.email=local@example.test",*args],cwd=self.root,text=True,stderr=subprocess.PIPE).strip()

    def test_isolation_and_idempotence(self):
        first=prepare(self.root,"work",self.sha,32,self.spec)
        self.assertEqual(first,prepare(self.root,"work",self.sha,32,self.spec))
        second=prepare(self.root,"work",self.sha,32,dict(self.spec,goal="Второй пример"))
        self.assertNotEqual(first,second)
        self.assertEqual(self.git("branch","--show-current"),"work")
        self.assertEqual(self.git("rev-parse",first),self.sha)
        self.assertEqual(self.git("remote"),"")
        self.assertFalse(self.git("status","--porcelain"))

    def test_moved_base_or_existing_work_never_reset(self):
        branch=prepare(self.root,"work",self.sha,32,self.spec)
        self.git("switch","-c","other")
        self.git("commit","--allow-empty","-m","another")
        moved=self.git("rev-parse","HEAD")
        self.git("update-ref","refs/heads/"+branch,moved)
        with self.assertRaises(ValueError):
            prepare(self.root,"work",self.sha,32,self.spec)
        self.assertEqual(self.git("rev-parse",branch),moved)
        self.git("update-ref","refs/heads/work",moved)
        with self.assertRaises(ValueError):
            prepare(self.root,"work",self.sha,33,self.spec)
        self.assertEqual(len(self.git("branch","--list","audit/*").splitlines()),1)

    def test_invalid_ref_or_incomplete_spec(self):
        for ref in ["work\ninvalid","../work","--all","unknown"]:
            with self.assertRaises(ValueError):
                prepare(self.root,ref,self.sha,32,self.spec)
        with self.assertRaises(ValueError):
            prepare(self.root,"work",self.sha,32,{})
