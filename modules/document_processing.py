"""Resume document processing for SkillForge AI (Stage 2).

This module is deliberately free of any Streamlit code so it can be tested on its
own and reused by later stages.  It does three things:

1. Validates an upload (extension, size, empty file, file signature).
2. Extracts text from PDF, DOCX, and plain-text files held in memory.
3. Turns every failure into a ``DocumentProcessingError`` carrying a clear,
   user-facing message.

Privacy rules followed here:
* Files are handled purely as in-memory ``bytes``; nothing is written to disk.
* Document content is never logged.  When something fails we log only the
  *type* of the underlying exception, never its message or any text.
* Error messages never include document content.

Known limitations (also stated in the UI where relevant):
* No OCR.  Scanned/image-only PDFs produce no text and are reported as such.
* DOCX text inside text boxes, shapes, or nested tables is not extracted.
* PDF text order depends on how the PDF was authored; multi-column layouts
  may be read in an unexpected order.
"""

from __future__ import annotations

import io
import logging
import os
import re
import zipfile
from dataclasses import dataclass
from typing import Iterator, List, Optional, Tuple

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader
from pypdf.errors import DependencyError

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Limits and constants
# --------------------------------------------------------------------------- #
MAX_FILE_SIZE_MB = 5
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS: Tuple[str, ...] = (".pdf", ".docx", ".txt")

# A resume longer than this is almost certainly the wrong file, and very long
# PDFs would make the app slow.
MAX_PDF_PAGES = 15

# Guards against "zip bombs": a tiny DOCX that expands to gigabytes.
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024

# Fewer letters/digits than this and we treat the document as "no real text".
MIN_MEANINGFUL_CHARS = 50

PDF_SIGNATURE = b"%PDF-"
ZIP_SIGNATURE = b"PK\x03\x04"
# Old binary Office files (.doc) and *password-protected* .docx share this header.
OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class DocumentProcessingError(Exception):
    """Base class. ``user_message`` is safe to show directly to the user."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class UnsupportedFileTypeError(DocumentProcessingError):
    """The file extension is unsupported."""


class EmptyFileError(DocumentProcessingError):
    """The upload contains zero bytes."""


class FileTooLargeError(DocumentProcessingError):
    """The file is larger than the size, page, or expansion limit."""


class InvalidDocumentError(DocumentProcessingError):
    """The file is corrupted, or its contents do not match its extension."""


class PasswordProtectedError(DocumentProcessingError):
    """The PDF is encrypted and cannot be opened without a password."""


class NoExtractableTextError(DocumentProcessingError):
    """The document opened fine but contains no meaningful text."""


# --------------------------------------------------------------------------- #
# Result type
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ExtractionResult:
    """Outcome of a successful extraction.

    Deliberately stores no filename and no original bytes, only the text and
    a few facts about it.
    """

    text: str
    file_type: str  # "pdf", "docx", or "txt"
    page_count: Optional[int]  # PDFs only; DOCX has no reliable page count
    warnings: Tuple[str, ...] = ()

    @property
    def word_count(self) -> int:
        return len(self.text.split())

    @property
    def char_count(self) -> int:
        return len(self.text)


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate_upload(filename: str, data: bytes) -> str:
    """Check an upload and return its file type (``"pdf"`` or ``"docx"``).

    Order matters: extension first (cheap), then emptiness, then size, then the
    file signature, which catches e.g. a .txt file renamed to .pdf.

    Raises:
        UnsupportedFileTypeError, EmptyFileError, FileTooLargeError,
        InvalidDocumentError
    """
    extension = os.path.splitext(filename or "")[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        if extension == ".doc":
            raise UnsupportedFileTypeError(
                "Older .doc files are not supported. Open the file in Word and "
                "use 'Save As' to save it as .docx or PDF, then upload it again."
            )
        shown = extension if extension else "no file extension"
        raise UnsupportedFileTypeError(
            f"Unsupported file type ({shown}). Please upload a PDF, DOCX, or plain-text (.txt) resume."
        )

    if len(data) == 0:
        raise EmptyFileError(
            "The uploaded file is empty (0 bytes). Please choose a different file."
        )

    if len(data) > MAX_FILE_SIZE_BYTES:
        size_mb = len(data) / (1024 * 1024)
        raise FileTooLargeError(
            f"This file is {size_mb:.1f} MB, which is over the {MAX_FILE_SIZE_MB} MB limit. "
            "Resumes are normally much smaller; try exporting a smaller version."
        )

    file_type = extension.lstrip(".")
    if file_type != "txt":
        _check_signature(file_type, data)
    return file_type


def _check_signature(file_type: str, data: bytes) -> None:
    """Confirm the first bytes match the claimed file type."""
    if file_type == "pdf":
        # The PDF spec allows a little junk before the header, so look in the first KB.
        if PDF_SIGNATURE not in data[:1024]:
            raise InvalidDocumentError(
                "This file does not look like a valid PDF. It may be damaged or "
                "may have been renamed from another format."
            )
    elif file_type == "docx":
        if data.startswith(OLE_SIGNATURE):
            raise InvalidDocumentError(
                "This file is not a standard .docx. It may be password-protected, "
                "or it may be an older .doc file that was renamed. Remove the "
                "password or re-save it as .docx, then upload it again."
            )
        if not data.startswith(ZIP_SIGNATURE):
            raise InvalidDocumentError(
                "This file does not look like a valid .docx document. It may be "
                "damaged or may have been renamed from another format."
            )


# --------------------------------------------------------------------------- #
# Text cleaning
# --------------------------------------------------------------------------- #
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(raw: str) -> str:
    """Normalise extracted text without changing its meaning.

    Removes control characters, unifies line endings, trims trailing spaces,
    and collapses runs of blank lines to a single blank line.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = _CONTROL_CHARS.sub("", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _has_meaningful_text(text: str) -> bool:
    return sum(ch.isalnum() for ch in text) >= MIN_MEANINGFUL_CHARS


def _finish(
    raw_text: str,
    file_type: str,
    page_count: Optional[int],
    warnings: List[str],
    no_text_message: str,
) -> ExtractionResult:
    """Clean the text, reject it if empty, and build the result."""
    text = clean_text(raw_text)
    if not _has_meaningful_text(text):
        raise NoExtractableTextError(no_text_message)
    if text.count("\ufffd") / max(len(text), 1) > 0.02:
        warnings.append(
            "Some characters could not be decoded properly. Please check the "
            "extracted text carefully and correct it below."
        )
    return ExtractionResult(text, file_type, page_count, tuple(warnings))


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
_PDF_NO_TEXT_MESSAGE = (
    "No readable text was found in this PDF. It may be a scanned document or an "
    "image-only PDF. SkillForge AI does not support OCR (reading text from "
    "images), so please upload a text-based PDF, or a DOCX version exported "
    "from Word or Google Docs."
)


def _unlock_pdf(reader: PdfReader) -> None:
    """Try to open an encrypted PDF with an empty password.

    Many PDFs are "encrypted" only to restrict printing/copying and open with a
    blank user password, so we try that before giving up.
    """
    try:
        outcome = reader.decrypt("")
    except DependencyError:
        # AES-encrypted PDFs need the optional ``cryptography`` package.
        raise PasswordProtectedError(
            "This PDF is encrypted in a way this installation cannot open. "
            "Remove the encryption or password (for example, re-export the PDF) "
            "and upload it again."
        ) from None
    if int(outcome) == 0:  # PasswordType.NOT_DECRYPTED
        raise PasswordProtectedError(
            "This PDF is password-protected. Remove the password and upload it "
            "again; SkillForge AI cannot open protected files."
        )


def extract_text_from_pdf(data: bytes) -> ExtractionResult:
    """Extract text from PDF bytes using pypdf.

    Raises:
        PasswordProtectedError, FileTooLargeError (too many pages),
        InvalidDocumentError (corrupted), NoExtractableTextError (no text).
    """
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            _unlock_pdf(reader)

        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise FileTooLargeError(
                f"This PDF has {page_count} pages, over the {MAX_PDF_PAGES}-page limit. "
                "Please upload just your resume."
            )

        page_texts = []
        pages_without_text = []
        for number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:  # one bad page should not sink the whole file
                logger.warning("PDF page extraction failed (%s)", type(exc).__name__)
                page_text = ""
            if not _has_meaningful_text(clean_text(page_text)):
                pages_without_text.append(number)
            page_texts.append(page_text)
    except DocumentProcessingError:
        raise
    except Exception as exc:
        # Log only the exception type: messages can echo parts of the file.
        logger.warning("PDF could not be parsed (%s)", type(exc).__name__)
        raise InvalidDocumentError(
            "This PDF could not be read. The file may be corrupted or damaged. "
            "Try opening it in a PDF viewer, re-exporting it, and uploading it again."
        ) from None

    warnings: List[str] = []
    if pages_without_text and len(pages_without_text) < page_count:
        listed = ", ".join(str(n) for n in pages_without_text)
        warnings.append(
            f"No readable text was found on page(s) {listed}. Those pages may be "
            "scanned images, so some content may be missing."
        )
    return _finish("\n\n".join(page_texts), "pdf", page_count, warnings, _PDF_NO_TEXT_MESSAGE)


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #
_DOCX_NO_TEXT_MESSAGE = (
    "No readable text was found in this DOCX file. If your resume is built from "
    "text boxes or images, copy the content into normal paragraphs and try again."
)


def _check_docx_expansion(data: bytes) -> None:
    """Reject DOCX files that expand to an unreasonable size when unzipped."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        total = sum(info.file_size for info in archive.infolist())
    if total > MAX_DOCX_UNCOMPRESSED_BYTES:
        raise FileTooLargeError(
            "This DOCX file expands to an unusually large size and cannot be processed."
        )


def _iter_table_lines(table: Table) -> Iterator[str]:
    """Yield one ``a | b | c`` line per table row, skipping merged-cell repeats.

    Many resumes use tables for layout, so table text must not be dropped.
    python-docx returns a merged cell once per grid column it spans; we de-duplicate.
    """
    for row in table.rows:
        seen = set()
        cells = []
        for cell in row.cells:
            if cell._tc in seen:
                continue
            seen.add(cell._tc)
            cell_text = " / ".join(
                part.strip() for part in cell.text.split("\n") if part.strip()
            )
            if cell_text:
                cells.append(cell_text)
        if cells:
            yield " | ".join(cells)


def _iter_docx_lines(document) -> Iterator[str]:
    """Yield document text in reading order: headers, then paragraphs/tables."""
    seen_headers = set()
    for section in document.sections:
        if section.header.is_linked_to_previous:
            continue  # inherits an earlier header (or has none); avoids creating one
        for paragraph in section.header.paragraphs:
            line = paragraph.text.strip()
            if line and line not in seen_headers:
                seen_headers.add(line)
                yield line

    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document).text
        elif child.tag == qn("w:tbl"):
            yield from _iter_table_lines(Table(child, document))


def extract_text_from_docx(data: bytes) -> ExtractionResult:
    """Extract text from DOCX bytes using python-docx.

    Raises:
        FileTooLargeError (zip bomb), InvalidDocumentError (corrupted / not a
        real DOCX), NoExtractableTextError (no text).
    """
    try:
        _check_docx_expansion(data)
        document = Document(io.BytesIO(data))
        raw_text = "\n".join(_iter_docx_lines(document))
    except DocumentProcessingError:
        raise
    except Exception as exc:
        logger.warning("DOCX could not be parsed (%s)", type(exc).__name__)
        raise InvalidDocumentError(
            "This DOCX file could not be read. It may be corrupted or may not be a "
            "real Word document. Try opening and re-saving it in Word, then upload it again."
        ) from None

    return _finish(raw_text, "docx", None, [], _DOCX_NO_TEXT_MESSAGE)


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def process_resume(filename: str, data: bytes) -> ExtractionResult:
    """Validate an uploaded resume and extract its text.

    This is the only function the UI needs to call.  Everything happens in
    memory; the bytes are never written anywhere.

    Raises:
        DocumentProcessingError (or a subclass) with a user-safe ``user_message``.
    """
    file_type = validate_upload(filename, data)
    if file_type == "pdf":
        return extract_text_from_pdf(data)
    if file_type == "docx":
        return extract_text_from_docx(data)
    return _extract_plain_text(data)


def _extract_plain_text(data: bytes) -> ExtractionResult:
    if PDF_SIGNATURE in data[:1024] or data.startswith((ZIP_SIGNATURE, OLE_SIGNATURE)):
        raise InvalidDocumentError("The contents do not match a plain-text file. Upload it using its original file type.")
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        raise InvalidDocumentError("This text could not be decoded. Save the resume as UTF-8 and try again.") from None
    if _CONTROL_CHARS.search(text):
        raise InvalidDocumentError("The file contains binary data. Upload a plain-text resume saved as UTF-8.")
    return _finish(text, "txt", None, [], "No readable resume text was found in this file.")
