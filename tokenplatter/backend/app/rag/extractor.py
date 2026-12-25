import csv
import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.errors import AppError

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv", ".md"}
ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
}


@dataclass(frozen=True)
class ExtractedSegment:
    """Extracted text segment with optional 1-based PDF page number."""

    text: str
    page: int | None = None
    is_csv: bool = False
    csv_header: str | None = None


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated file metadata and SHA-256 content hash."""

    safe_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    content_hash: str
    stored_name: str


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    return cleaned or "document"


def validate_upload(
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
    max_upload_mb: int,
) -> ValidatedUpload:
    """Validate extension, MIME type, file signature, size, and filename."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            code="UNSUPPORTED_FILE_TYPE",
            message=f"Unsupported file type '{ext}'. Allowed: PDF, DOCX, TXT, CSV, MD.",
            status_code=400,
        )

    size_bytes = len(raw_bytes)
    max_bytes = max_upload_mb * 1024 * 1024
    if size_bytes == 0 or size_bytes > max_bytes:
        raise AppError(
            code="INVALID_FILE_SIZE",
            message=f"File must be between 1 byte and {max_upload_mb} MB.",
            status_code=400,
        )

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TYPES[ext]:
        raise AppError(
            code="INVALID_MIME_TYPE",
            message=f"MIME type '{mime}' does not match extension '{ext}'.",
            status_code=400,
        )

    # Magic-byte signature checks for binary formats
    if ext == ".pdf" and not raw_bytes.startswith(b"%PDF-"):
        raise AppError(
            code="INVALID_FILE_SIGNATURE",
            message="File signature does not match a valid PDF document.",
            status_code=400,
        )
    if ext == ".docx" and not raw_bytes.startswith(b"PK\x03\x04"):
        raise AppError(
            code="INVALID_FILE_SIGNATURE",
            message="File signature does not match a valid DOCX document.",
            status_code=400,
        )

    content_hash = hashlib.sha256(raw_bytes).hexdigest()
    stored_name = f"{uuid.uuid4().hex}{ext}"
    return ValidatedUpload(
        safe_filename=safe_name,
        extension=ext,
        mime_type=mime,
        size_bytes=size_bytes,
        content_hash=content_hash,
        stored_name=stored_name,
    )


def extract_segments(extension: str, raw_bytes: bytes) -> tuple[list[ExtractedSegment], int | None]:
    """Extract text segments from validated file bytes. Returns (segments, page_count)."""
    if extension == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        page_count = len(reader.pages)
        segments: list[ExtractedSegment] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                segments.append(ExtractedSegment(text=text, page=idx))
        if not segments:
            raise AppError(
                code="SCANNED_PDF_UNSUPPORTED",
                message=(
                    "Scanned PDF with no extractable text is not supported "
                    "(OCR is out of scope)."
                ),
                status_code=422,
            )
        return segments, page_count

    if extension == ".docx":
        doc = DocxDocument(io.BytesIO(raw_bytes))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        if not paragraphs:
            raise AppError(
                code="EMPTY_DOCUMENT",
                message="DOCX document contains no extractable text.",
                status_code=422,
            )
        return [ExtractedSegment(text="\n\n".join(paragraphs), page=None)], None

    if extension == ".csv":
        try:
            decoded = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(
                code="INVALID_ENCODING",
                message="CSV file must be valid UTF-8.",
                status_code=400,
            ) from exc
        rows = list(csv.reader(io.StringIO(decoded)))
        if not rows:
            raise AppError(
                code="EMPTY_DOCUMENT",
                message="CSV file is empty.",
                status_code=422,
            )
        header = ", ".join(rows[0])
        body_lines = [", ".join(r) for r in rows[1:] if any(cell.strip() for cell in r)]
        if not body_lines:
            return [ExtractedSegment(text=header, page=None, is_csv=True, csv_header=header)], None
        return [
            ExtractedSegment(
                text="\n".join(body_lines),
                page=None,
                is_csv=True,
                csv_header=header,
            )
        ], None

    # .txt or .md
    try:
        decoded_text = raw_bytes.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise AppError(
            code="INVALID_ENCODING",
            message="Text file must be valid UTF-8.",
            status_code=400,
        ) from exc
    if not decoded_text:
        raise AppError(
            code="EMPTY_DOCUMENT",
            message="Document is empty.",
            status_code=422,
        )
    return [ExtractedSegment(text=decoded_text, page=None)], None
