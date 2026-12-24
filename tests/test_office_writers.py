"""Independent writers for the offline office integration trial."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from pilots.project_files import ProjectFiles
from pilots.project_table import check_table
from test_checklist_export import _READY

_COLUMNS = ("Итого", "Код", "Контакт")
_MAP = dict(headers=_COLUMNS, amount="Итого", email="Контакт")
_ROWS = [_COLUMNS, (5.25, "004", "a@example.test"), (-2, "040", "A@example.test"),
         (None, "019", None)]
_EXPECTED = (b"record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n"
             b"3;email_missing|amount_missing\n")


def writer_a(change=None):
    import openpyxl
    out = BytesIO()
    book = openpyxl.Workbook()
    cover = book.active
    cover.title = "Заметки"
    cover.append(["=2+2" if change == "formula" else "Внутренний текст"])
    data = book.create_sheet("Заказы")
    for row in _ROWS:
        data.append(row)
    if change == "hidden":
        data.sheet_state = "hidden"
    book.save(out)
    book.close()
    return out.getvalue()


def writer_b(change=None):
    import xlsxwriter
    out = BytesIO()
    with xlsxwriter.Workbook(out, {"in_memory": True}) as book:
        cover = book.add_worksheet("Заметки")
        cover.write(0, 0, "=2+2" if change == "formula" else "Внутренний текст")
        data = book.add_worksheet("Заказы")
        for index, row in enumerate(_ROWS):
            data.write_row(index, 0, row)
        if change == "hidden":
            data.hide()
    return out.getvalue()


@unittest.skipUnless(_READY and find_spec("openpyxl") and find_spec("xlsxwriter"),
                     "Optional offline office tools unavailable")
class IndependentWriters(unittest.TestCase):
    def test_distinct_writers_same_checked_editions(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "demo"
            project.mkdir(mode=0o700)
            actor = ("worker", "demo")
            store = ProjectFiles(root, {actor: {"read", "create"}})
            results = []
            for writer in (writer_a, writer_b):
                for change in (None, "formula", "hidden"):
                    name = f"{writer.__name__}-{change}.xlsx"
                    source = writer(change)
                    self.assertTrue(store.create(*actor, name, source))
                    if change:
                        with self.assertRaises(ValueError):
                            check_table(store, *actor, name, sheet="Заказы", revision=1, **_MAP)
                        continue
                    stats = check_table(store, *actor, name, sheet="Заказы", revision=1, **_MAP)
                    self.assertEqual(stats["records"], 3)
                    self.assertEqual(store.read(*actor, name), source)
                    results.append(store.read(*actor, stats["output"]))
                    with ZipFile(BytesIO(results[-1])) as bundle:
                        self.assertEqual(bundle.read("checks.csv"), _EXPECTED)
            self.assertEqual(results[0], results[1])
            self.assertEqual(len(list(project.glob("*.zip"))), 2)
