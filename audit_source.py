"""Read only the pinned owner-approved copy. Do not fetch links or run document content."""
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ORIGINAL = ROOT/"audits/2026-12-22.docx"
DIGEST = "159e82ff9a60ccf65e56b8b29608a3c19000cba10cb7f18ce4f9ba55513da894"


def extract():
    if sha256(ORIGINAL.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Approved source changed")
    with ZipFile(ORIGINAL) as archive:
        body = ET.fromstring(archive.read("word/document.xml")).find("{*}body")
        links = {r.attrib["Id"]: r.attrib["Target"] for r in
                 ET.fromstring(archive.read("word/_rels/document.xml.rels"))
                 if r.attrib.get("TargetMode") == "External"}
    lines, tables, steps, first, outcomes = [], [], {}, [], []
    code = False
    for node in body:
        if node.tag.endswith("}tbl"):
            rows = [["".join(c.itertext()) for c in r.findall("{*}tc")] for r in node.findall("{*}tr")]
            tables.append(rows)
            if rows[0][0] == "№":
                for num, title in rows[1:]:
                    if int(num) != len(steps)+1:
                        raise ValueError("Unordered audit")
                    steps[int(num)] = title.removesuffix(".")
            if rows[0][:2] == ["Ответ", "Шаг"]:
                first = [int(r[1]) for r in rows[1:]]
            lines.append("")
            for row in [rows[0], ["---"]*len(rows[0]), *rows[1:]]:
                lines.append("| " + " | ".join(x.replace("|",r"\|") for x in row) + " |")
            lines.append("")
            continue
        if not node.tag.endswith("}p"):
            continue
        text = ""
        for child in node:
            part = "".join(child.itertext())
            if child.tag.endswith("}hyperlink"):
                target = links[child.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
                if not target.startswith("https://github.com/bramanproject/Skynet/"):
                    raise ValueError("Unexpected destination")
                part = f"[{part}]({target})"
            text += part
        if text.startswith("Результат: "):
            outcomes.append(text.partition(": ")[2])
        if text.startswith("```"):
            if not code:
                lines.append("")
            code = not code
            lines.append(text)
        elif code:
            lines.append(text)
        elif node.find("./{*}pPr/{*}numPr") is not None:
            if lines and not lines[-1].startswith("- "):
                lines.append("")
            lines.append("- "+text)
        elif text:
            style = node.find("./{*}pPr/{*}pStyle")
            if style is not None:
                level = int(next(iter(style.attrib.values()))[-1])
                text = "#" * (min(level+1, 3) if lines else 1) + " " + text
            lines += ["",text]
    if code or len(steps)!=100 or len(tables)!=18 or len(first)!=15:
        raise ValueError("Incomplete audit")
    return "\n".join(lines).strip()+"\n", steps, first, outcomes, tables


if __name__ == "__main__":
    print(extract()[0], end="")
