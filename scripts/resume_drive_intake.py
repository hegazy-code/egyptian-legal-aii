"""Apply a batch of authorized Drive downloads to a recovered staging catalog.

Run with the staging SQLite path and feed JSON objects with id and base64
content or a local file path, one per line. Rows are committed individually.
"""
import argparse
import base64
import binascii
import hashlib
import io
import json
import re
import sqlite3
import subprocess
import tempfile
import unicodedata
import uuid
from collections import Counter
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from zipfile import BadZipFile

import fitz
from docx import Document
from lxml import etree


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_digest(texts):
    combined = unicodedata.normalize("NFC", " ".join(texts))
    return digest(" ".join(combined.split()).encode())


@lru_cache(maxsize=1)
def require_arabic_ocr():
    languages = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, check=True, timeout=10,
    )
    if b"ara" not in languages.stdout.splitlines():
        raise ValueError("Tesseract Arabic language data is unavailable")


def ocr(data):
    try:
        require_arabic_ocr()
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "ara+eng"],
            input=data, capture_output=True, check=True, timeout=90,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Arabic OCR unavailable or failed") from exc
    return result.stdout.decode("utf-8").strip()


def document_pages(raw, mime):
    if mime == "application/pdf":
        with fitz.open(stream=raw, filetype="pdf") as document:
            for page in document:
                native = page.get_text().replace("\x00", "").strip()
                if len(re.findall(r"\w", native)) >= 20:
                    yield page.number + 1, native, "pdf_text"
                    continue
                try:
                    scanned = ocr(page.get_pixmap(dpi=200).tobytes("png"))
                except ValueError:
                    yield page.number + 1, native, "ocr_pending"
                    continue
                yield page.number + 1, scanned or native, "ocr" if scanned else "ocr_pending"
    elif mime.startswith("image/"):
        yield 1, ocr(raw), "ocr"
    elif mime == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
        from pptx import Presentation

        presentation = Presentation(io.BytesIO(raw))
        for index, slide in enumerate(presentation.slides, start=1):
            paragraphs = ["".join(p.xpath(".//a:t/text()")) for p in slide._element.xpath(".//a:p")]
            yield index, "\n".join(filter(None, paragraphs)), "pptx_text"
    elif mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(raw), read_only=True)
        try:
            for sheet in workbook.worksheets:
                rows = ["\t".join("" if cell is None else str(cell) for cell in row).rstrip("\t")
                        for row in sheet.iter_rows(values_only=True)]
                text = "\n".join(filter(None, rows))
                if text:
                    yield None, f"{sheet.title}\n{text}", "xlsx_text"
        finally:
            workbook.close()
    elif mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        document = Document(io.BytesIO(raw))
        parts = [document.part]
        for relationship in document.part.rels.values():
            if not relationship.is_external and relationship.reltype.rsplit("/", 1)[-1] in {"header", "footer"}:
                parts.append(relationship.target_part)
        paragraphs = [
            "".join(p.xpath(".//w:t/text()"))
            for part in parts
            for p in part.element.xpath(".//w:p")
        ]
        yield None, "\n".join(paragraphs).strip(), "docx_text"
    elif mime == "application/msword":
        if raw.lstrip().startswith(b"{\\rtf"):
            result = subprocess.run(
                ["pandoc", "--from=rtf", "--to=plain"],
                input=raw, capture_output=True, check=True, timeout=60,
            )
            yield None, result.stdout.decode("utf-8").strip(), "rtf_text"
            return
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.doc"
            path.write_bytes(raw)
            result = subprocess.run(
                ["antiword", "-w", "0", "-m", "UTF-8.txt", str(path)],
                capture_output=True, check=True, timeout=60,
            )
        yield None, result.stdout.decode("utf-8").strip(), "antiword"
    else:
        raise ValueError("Unsupported format")


def ingest(connection, asset, record, fingerprints):
    if "~$" in asset["title"] and (asset["byte_size"] or 0) < 1024:
        return "excluded_temporary", None, [], None
    if record.get("path"):
        raw = Path(record["path"]).read_bytes()
    elif record.get("base64"):
        raw = base64.b64decode(record["base64"], validate=True)
    else:
        return "pending", None, [], "Download did not return file bytes"
    if asset["byte_size"] is not None and len(raw) != asset["byte_size"]:
        return "pending", None, [], "Downloaded byte count differs from inventory"
    if not raw:
        return "excluded_empty", None, [], None
    checksum = digest(raw)
    duplicate = connection.execute(
        """SELECT external_file_id FROM library_assets AS a
           WHERE a.sha256 = ? AND a.id != ? AND a.extraction_status IN
               ('extracted_unverified', 'ocr_unverified', 'duplicate')
           ORDER BY a.extraction_status = 'duplicate', a.external_file_id LIMIT 1""",
        (checksum, asset["id"]),
    ).fetchone()
    if duplicate:
        return "duplicate", checksum, [], duplicate[0]

    pages = list(document_pages(raw, asset["mime_type"]))
    chunks = [p for p in pages if p[1]]
    incomplete = any(p[2] == "ocr_pending" for p in pages)
    if not chunks:
        return "needs_ocr" if incomplete else "needs_review", checksum, [], "No text extracted"
    signature = text_digest(p[1] for p in chunks)
    match = fingerprints.get(signature) if not incomplete else None
    # Text matches retain the full text because editions can share text
    # despite different page numbering or images.
    if match:
        return "possible_duplicate", checksum, chunks, match
    if incomplete:
        return "partial_ocr_unverified", checksum, chunks, "One or more pages need OCR"
    return ("ocr_unverified" if any(p[2] == "ocr" for p in chunks) else "extracted_unverified",
            checksum, chunks, None)


def run(database, records):
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_stage_library_sha ON library_assets(sha256)")
        existing = connection.execute(
            """SELECT a.external_file_id, c.text FROM library_assets a
               JOIN library_text_chunks c ON a.id = c.asset_id
               WHERE a.extraction_status IN ('extracted_unverified', 'ocr_unverified')
               ORDER BY a.external_file_id, c.chunk_index"""
        )
        fingerprints = {
            text_digest(row[1] for row in rows): file_id
            for file_id, rows in groupby(existing, key=lambda row: row[0])
        }
        counts = Counter()
        for record in records:
            asset = connection.execute(
                """SELECT * FROM library_assets WHERE provider = 'google_drive'
                   AND external_file_id = ? AND extraction_status = 'pending'""",
                (record["id"],),
            ).fetchone()
            if not asset:
                counts["already_handled"] += 1
                continue
            try:
                status, checksum, chunks, detail = ingest(connection, asset, record, fingerprints)
            except (ValueError, OSError, RuntimeError, BadZipFile, etree.XMLSyntaxError,
                    subprocess.SubprocessError, binascii.Error) as exc:
                status, checksum, chunks, detail = "pending", None, [], type(exc).__name__
            with connection:
                if status != "pending":
                    connection.execute(
                        "UPDATE library_assets SET extraction_status=?, sha256=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (status, checksum, asset["id"]),
                    )
                    connection.executemany(
                        """INSERT INTO library_text_chunks
                           (id, asset_id, chunk_index, page_start, page_end, text,
                            extraction_method, verified, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
                        [(str(uuid.uuid4()), asset["id"], index, page, page, text, method)
                         for index, (page, text, method) in enumerate(chunks)],
                    )
            if status in {"extracted_unverified", "ocr_unverified"}:
                fingerprints[text_digest(p[1] for p in chunks)] = record["id"]
            counts[status] += 1
            print(json.dumps({"id": record["id"], "status": status, "chunks": len(chunks), "detail": detail}))
        return counts


if __name__ == "__main__":
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staging_database", type=Path)
    args = parser.parse_args()
    if not args.staging_database.is_file():
        parser.error("Staging database does not exist")
    print(json.dumps(run(args.staging_database, map(json.loads, sys.stdin))), file=sys.stderr)
