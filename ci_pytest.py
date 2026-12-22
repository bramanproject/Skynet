"""Require the collected suite and a minimum number of successful test cases."""
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def check(report, minimum=815):
    cases = ET.parse(report).findall(".//testcase")
    passed = sum(all(case.find(tag) is None for tag in ("failure","error","skipped"))
                 for case in cases)
    if passed < minimum or len(cases) != passed:
        raise SystemExit(f"Insufficient test evidence: {passed}/{len(cases)}, minimum {minimum}")
    print(f"Verified {passed} tests, no skips")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"results.xml"
        subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "tests",
                        "--junitxml", str(path)], check=True)
        check(path)
