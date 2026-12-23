"""Local development checkout only. Never fetch, push, switch branches or run a build."""
import hashlib
import json
from pathlib import Path
import re
import subprocess


def prepare(root, base, expected, number, specification):
    """Atomically bind a new branch to an exact local base. No side effects on conflicts."""
    if (type(number) is not int or not 1<=number<=100 or not isinstance(specification,dict)
            or not all(isinstance(specification.get(k),str) and specification[k].strip()
                       for k in ("goal","inputs","output","acceptance","rollback"))
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,150}",base)
            or not re.fullmatch("[0-9a-f]{40}",expected)):
        raise ValueError("Invalid change")
    root=Path(root).resolve(strict=True)
    if not (root/".git").is_dir() or (root/".git").is_symlink():
        raise ValueError("Dedicated local repository required")
    encoded=json.dumps(specification,sort_keys=True,allow_nan=False).encode()
    if len(encoded)>32000:
        raise ValueError("Specification too large")
    token=hashlib.sha256(encoded).hexdigest()[:20]
    name=f"audit/a{number:03}-{expected[:12]}-{token}"
    def git(*args,stdin=None):
        proc=subprocess.run(["git","-c","core.hooksPath=/dev/null",*args],
                            cwd=root, input=stdin, capture_output=True,text=True,timeout=10,
                            env={"PATH":"/usr/bin:/bin","GIT_CONFIG_NOSYSTEM":"1",
                                 "GIT_CONFIG_GLOBAL":"/dev/null","GIT_NO_LAZY_FETCH":"1",
                                 "GIT_NO_REPLACE_OBJECTS":"1","GIT_ALLOW_PROTOCOL":""})
        if proc.returncode:
            raise ValueError("Local branch unavailable or changed")
        return proc.stdout.strip()
    source="refs/heads/"+base
    target="refs/heads/"+name
    git("check-ref-format",source)
    if git("cat-file","-t",expected)!="commit":
        raise ValueError("Commit required")
    exists=git("for-each-ref","--format=%(objectname)",target)
    action="verify" if exists else "create"
    git("update-ref","--no-deref","--stdin",stdin=(
        f"start\nverify {source} {expected}\n{action} {target} {expected}\nprepare\ncommit\n"))
    return name
