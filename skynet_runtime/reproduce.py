"""Offline regression test generation from packaged synthetic cases only."""
import ast
import hashlib
from . import improvement, text_lab


def reproduce():
    model,report = text_lab.experiment()
    cases = []
    for label,title in text_lab.samples(improvement.CONTROL):
        guess = (text_lab.rules(title) or (model.predict(title,report["threshold"]),))[0]
        if guess and guess!=label:
            cases.append((title,label))
    return cases


def source():
    lines = ["import unittest", "from skynet_runtime import text_lab", "",
             "class PrecisionRegression(unittest.TestCase):"]
    cases = reproduce()
    if not cases:
        lines.append("    pass")
    for title,label in cases:
        key = hashlib.sha256(title.encode()).hexdigest()[:12]
        lines.extend([f"    def test_case_{key}(self):",
                      "        model, report = text_lab.experiment()",
                      f"        title = {title!r}",
                      "        result = (text_lab.rules(title) or (model.predict(title,report['threshold']),))[0]",
                      f"        self.assertEqual(result, {label!r})"])
    code = "\n".join(lines)+"\n"
    ast.parse(code)
    return code


if __name__=="__main__":
    print(source(),end="")
