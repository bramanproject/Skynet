"""Rehearse two competing changes without touching the actual checkout or network."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("git"), "requires a local git binary")
class ParallelChanges(unittest.TestCase):
    def test_conflict_requires_verified_resolution(self):
        with tempfile.TemporaryDirectory() as cwd:
            path = Path(cwd, "departments.txt")
            env = dict(PATH=os.environ["PATH"], HOME=cwd, GIT_CONFIG_NOSYSTEM="1",
                       GIT_TERMINAL_PROMPT="0", LC_ALL="C")
            def git(*args, expected=0):
                r = subprocess.run(["git","-c","user.name=Fixture","-c","user.email=test@example.invalid",
                                    "-c","commit.gpgsign=false",*args], cwd=cwd,env=env,
                                   capture_output=True,text=True,timeout=10)
                self.assertEqual(r.returncode,expected,r.stderr)
                return r.stdout.strip()
            def commit(text):
                path.write_text(text+"\n")
                git("add",path.name)
                git("commit","-m","fixture")
                return git("rev-parse","HEAD")
            git("init","-b","verified")
            base = commit("owner")
            git("switch","-c","media",base)
            first = commit("owner media")
            git("switch","-c","research",base)
            second = commit("owner research")
            git("switch","-c","review",first)
            git("merge","--no-edit",second,expected=1)
            self.assertTrue(git("ls-files","-u"))
            self.assertEqual(git("rev-parse","verified"),base)
            merged = commit("owner media research")
            self.assertEqual(git("show","-s","--format=%P",merged),first+" "+second)
            self.assertEqual(path.read_text().split(),["owner","media","research"])
            git("update-ref","refs/heads/verified",merged,base)
            self.assertEqual(git("show","verified:"+path.name),"owner media research")
            self.assertEqual(git("rev-parse","media"),first)
            self.assertEqual(git("rev-parse","research"),second)
