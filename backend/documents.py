"""Bounded, location-aware extraction. Never evaluate spreadsheet formulas."""
import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
import re
from zipfile import ZipFile

from config import MAX_CHUNKS


@dataclass(frozen=True)
class Passage:
    body: str
    location: str


def sanitize_department(value: str) -> str:
    key = re.sub(r"[ _]+", "_", value.strip().lower())
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9_-]{0,55}[a-z0-9])?", key):
        raise ValueError("Use 1–57 letters or digits, with spaces, hyphens or underscores inside.")
    return key


def split_text(text, size=900, overlap=110):
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\x00", " ")).strip()
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end != len(text):
            # Prefer a paragraph, a sentence or a word break to a cut inside a word.
            for separator in ("\n\n", ". ", "\n", " "):
                cut = text.rfind(separator, start + size // 2, end)
                if cut >= 0:
                    end = cut + len(separator)
                    break
        piece = text[start:end].strip()
        if piece:
            yield piece
        if end == len(text):
            return
        start = end - overlap


def cells(row):
    return ["" if v is None else str(v).strip() for v in row]


def table_passages(rows, sheet=""):
    headers, group = None, []
    prefix = f"{sheet} · " if sheet else ""

    def emit():
        first, last = group[0][0], group[-1][0]
        loc = f"Row {first}" if first == last else f"Rows {first}–{last}"
        for part in split_text("\n".join(line for _, line in group)):
            yield Passage(part, prefix + loc)

    for index, row in enumerate(rows, 1):
        if index > 100000 or len(row) > 512:
            raise ValueError("Split tables above 100,000 rows or 512 columns before uploading.")
        values = cells(row)
        if not any(values):
            continue
        if headers is None:
            headers = values
            continue
        pairs = []
        for i, value in enumerate(values):
            if value:
                key = headers[i] if i < len(headers) and headers[i] else f"Column {i + 1}"
                pairs.append(f"{key}: {value}")
        line = f"Row {index} | " + " | ".join(pairs)
        if group and (len(group) >= 5 or sum(len(v) + 1 for _, v in group) + len(line) > 900):
            yield from emit()
            group = []
        group.append((index, line))
    if group:
        yield from emit()


def topic_chunks(content):
    """Keep headings with their paragraph, without spilling into the next topic."""
    pending = []
    for block in re.split(r"\n[ \t]*\n+", content.replace("\r\n", "\n")):
        block = block.strip()
        if not block:
            continue
        if re.fullmatch(r"#{1,6} [^\n]+", block):
            pending.append(block)
            continue
        yield from split_text("\n".join([*pending, block]))
        pending.clear()
    if pending:
        yield from split_text("\n".join(pending))


def _extract(ext, data):
    if ext == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Remove PDF password protection first.")
        if len(reader.pages) > 500:
            raise ValueError("Split PDFs longer than 500 pages before uploading.")
        for idx, page in enumerate(reader.pages, 1):
            for part in topic_chunks(page.extract_text() or ""):
                yield Passage(part, f"Page {idx}")
    elif ext == "xlsx":
        from openpyxl import load_workbook
        with ZipFile(BytesIO(data)) as archive:
            if sum(f.file_size for f in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("The uncompressed workbook exceeds 64 MB.")
        book = load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)
        try:
            for sheet in book.worksheets:
                if (sheet.max_column or 0) > 512 or (sheet.max_row or 0) > 100000:
                    raise ValueError("This sheet exceeds 100,000 rows or 512 columns.")
                yield from table_passages(sheet.values, sheet.title)
        finally:
            book.close()
    elif ext == "xls":
        import xlrd
        book = xlrd.open_workbook(file_contents=data, on_demand=True)
        try:
            for sheet in book.sheets():
                yield from table_passages((sheet.row_values(i) for i in range(sheet.nrows)), sheet.name)
        finally:
            book.release_resources()
    elif ext in ("csv", "txt", "md"):
        content = data.decode("utf-8-sig")
        if "\x00" in content:
            raise ValueError("Please upload UTF-8 text.")
        if ext == "csv":
            yield from table_passages(csv.reader(StringIO(content, newline=""), strict=True))
        else:
            for i, part in enumerate(topic_chunks(content), 1):
                yield Passage(part, f"Section {i}")
    else:
        raise ValueError("Supported formats are PDF, XLSX, XLS, CSV, TXT and Markdown.")


def extract_chunks(filename, data):
    items = []
    try:
        for passage in _extract(filename.lower().rsplit(".", 1)[-1], data):
            if len(items) >= MAX_CHUNKS:
                raise ValueError(f"File exceeds {MAX_CHUNKS} passages. Split it into smaller files.")
            items.append(passage)
    except UnicodeError as exc:
        raise ValueError("Save this file in UTF-8 and try again.") from exc
    except ImportError as exc:
        raise RuntimeError("A file reader is missing. Install backend/requirements.txt.") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not parse the file. Check its format and contents.") from exc
    if not items:
        raise ValueError("No readable content found. Scanned PDFs need OCR and tables need data rows.")
    return items
