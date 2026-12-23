"""Recover tables whose PDF text preserves stable, aligned columns."""
from io import BytesIO
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from . import storage

_COLUMNS = re.compile(r"\S(?:[ ]{0,2}\S)*")


def _aligned_tables(text):
    rows = []
    positions = None
    for line in [*text.splitlines(), ""]:
        if not line.strip():
            if len(rows) >= 3:
                yield rows
            rows, positions = [], None
            continue
        matches = list(_COLUMNS.finditer(line.expandtabs()))
        starts = tuple(match.start() for match in matches)
        if not 2 <= len(starts) <= 12:
            if len(rows) >= 3:
                yield rows
            rows, positions = [], None
            continue
        if positions is not None and (len(starts) != len(positions)
                                     or any(abs(x - y) > 2 for x, y in zip(starts, positions))):
            if len(rows) >= 3:
                yield rows
            rows, positions = [], None
        if positions is None:
            positions = starts
        rows.append([match.group() for match in matches])


def extract_tables(document_id, *, start=1, end=None):
    data = storage.get_pdf(document_id)
    if data is None:
        return []
    try:
        reader = PdfReader(BytesIO(data))
        tables = []
        for page_number in range(start, min(end or len(reader.pages), len(reader.pages)) + 1):
            page = reader.pages[page_number - 1]
            layout = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
            tables.extend({"page": page_number, "rows": rows} for rows in _aligned_tables(layout or ""))
        return tables
    except (PdfReadError, ValueError, OSError):
        return []


def table_passages(tables):
    return [{"page": table["page"], "text": "\n".join(" | ".join(row) for row in table["rows"]),
             "source_kind": "table"} for table in tables]
