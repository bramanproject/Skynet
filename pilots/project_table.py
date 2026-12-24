"""Offline #31–33. Read an immutable input, publish one complete checked result."""
from concurrent.futures import CancelledError
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from . import excel_input, xlsx_table
from .csv_mapping import audit_mapped


def _bundle(report, revision, *, extras=None):
    # Document libraries stay out of the ordinary CSV workflow.
    from .checklist_export import export, verify_editions
    docx, pdf = export(report, revision=revision)
    verify_editions(report, revision, docx, pdf)
    members = {"checks.csv": report.encode(), "checklist.docx": docx, "checklist.pdf": pdf}
    if extras:
        if members.keys() & extras.keys():
            raise ValueError("Duplicate output name")
        members.update(extras)
    out = BytesIO()
    with ZipFile(out, "w") as dest:
        for name, value in members.items():
            dest.writestr(ZipInfo(name), value)
    with ZipFile(out) as z:
        if z.namelist() != list(members) or any(z.read(k) != v for k, v in members.items()):
            raise ValueError("Incomplete document set")
    return out.getvalue()


def inspect_table(source, name, sheet, headers, email, amount):
    """Read a selected table without publishing any intermediate file."""
    if (type(name) is not str or not name.endswith((".csv", ".xlsx"))
            or name.endswith(".checks.csv")
            or (sheet is not None and (type(sheet) is not str or not name.endswith(".xlsx")))):
        raise ValueError("Expected a project table")
    stem = name
    if sheet is not None:
        raw = excel_input.table_csv(source, sheet=sheet)
        # Separate outputs without reflecting untrusted sheet names into paths.
        if sheet != "Data":  # The canonical local writer always uses Data.
            stem = "sheet-" + sha256((name + "\0" + sheet).encode()).hexdigest()
    elif name.endswith(".xlsx"):
        raw = xlsx_table.table_csv(source)
    else:
        raw = source
    report = audit_mapped(raw, headers=headers, email=email, amount=amount)
    return stem, report


def check_table(store, actor, project, name, *, headers, email, amount, sheet=None,
                revision=None, cancelled=lambda: False):
    """Use an approved schema. Select an external sheet by exact visible name.

    Without a sheet only our own XLSX and ordinary CSV are accepted. A revision
    requests a single ZIP of the flags and their two document editions.
    New source bytes require a new source name. Retrying cannot replace a file.
    """
    if (type(name) is not str or len(name) > (115 if revision is not None else 116)
            or (revision is not None and (type(revision) is not int or not 1 <= revision <= 999999))):
        raise ValueError("Expected a project table")
    if cancelled() is not False:
        raise CancelledError()
    source = store.read(actor, project, name)
    stem, report = inspect_table(source, name, sheet, headers, email, amount)
    if revision is not None:
        if cancelled() is not False:
            raise CancelledError()
        result = _bundle(report, revision)
        target = stem + f".r{revision}.zip"
    else:
        result = report.encode()
        target = stem + ".checks.csv"
    if store.read(actor, project, name) != source:
        raise ValueError("Table changed during inspection")
    created = store.create(actor, project, target, result, cancelled=cancelled)
    if store.read(actor, project, target) != result:
        raise ValueError("Unverified result")
    stats = dict(created=created, records=len(report.splitlines()) - 1)
    if sheet is not None or revision is not None:
        stats["output"] = target
    return stats
