"""Tests for modules/document_processing.py (Stage 2).

Written with ``unittest`` classes, which pytest collects and runs natively, so
both of these work from the project root:

    python -m pytest tests -v
    python -m unittest discover -s tests -v

All test documents are generated in memory from clearly fake text.  No real
resume or personal data is used, and nothing is written to the repository.
"""

import io
import logging
import os
import tempfile
import unittest
import zipfile

from docx import Document
from pypdf import PdfReader, PdfWriter
from pypdf.errors import DependencyError

from modules.document_processing import (
    MAX_FILE_SIZE_BYTES,
    MAX_PDF_PAGES,
    EmptyFileError,
    ExtractionResult,
    FileTooLargeError,
    InvalidDocumentError,
    NoExtractableTextError,
    PasswordProtectedError,
    UnsupportedFileTypeError,
    clean_text,
    extract_text_from_docx,
    extract_text_from_pdf,
    process_resume,
    validate_upload,
)

SAMPLE_LINES = [
    "Jane Sample - Fictional Candidate",
    "Skills: Python, SQL, data analysis, communication",
    "Projects: Built a demo dashboard for a fictional bookstore",
]
SECRET_MARKER = "ZXQ_PRIVATE_MARKER_91827"


# --------------------------------------------------------------------------- #
# Helpers that build test documents in memory
# --------------------------------------------------------------------------- #
def make_text_pdf(lines):
    """Build a minimal one-page PDF containing ``lines`` of real, extractable text."""

    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    body = "".join(f"({esc(line)}) Tj T* " for line in lines)
    stream = f"BT /F1 12 Tf 72 720 Td 14 TL {body}ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)


def make_blank_pdf(pages=1):
    """A valid PDF with no text at all (what a scanned PDF looks like to pypdf)."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_mixed_pdf():
    """Page 1 has text, page 2 is blank."""
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(make_text_pdf(SAMPLE_LINES))))
    writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_encrypted_pdf(user_password, owner_password=None):
    """Encrypt the sample PDF; skip the calling test if encryption is unavailable."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_text_pdf(SAMPLE_LINES))))
    try:
        writer.encrypt(user_password, owner_password)
    except DependencyError:
        raise unittest.SkipTest("PDF encryption needs the 'cryptography' package")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_docx(paragraphs=(), table_rows=(), header_text=None):
    document = Document()
    if header_text:
        document.sections[0].header.paragraphs[0].text = header_text
    for text in paragraphs:
        document.add_paragraph(text)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r, row in enumerate(table_rows):
            for c, value in enumerate(row):
                table.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class _ListHandler(logging.Handler):
    """Collects every log record so a test can inspect them."""

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
class ValidateUploadTests(unittest.TestCase):
    def test_accepts_pdf_and_docx_case_insensitively(self):
        self.assertEqual(validate_upload("resume.PDF", b"%PDF-1.4 x"), "pdf")
        self.assertEqual(validate_upload("resume.DocX", b"PK\x03\x04 x"), "docx")

    def test_rejects_unsupported_extensions(self):
        for name in ("resume.txt", "resume.exe", "resume.pdf.exe", "resume", "resume.png"):
            with self.subTest(name=name):
                with self.assertRaises(UnsupportedFileTypeError):
                    validate_upload(name, b"%PDF-1.4 x")

    def test_legacy_doc_gets_specific_guidance(self):
        with self.assertRaises(UnsupportedFileTypeError) as ctx:
            validate_upload("resume.doc", b"anything")
        self.assertIn(".docx", ctx.exception.user_message)

    def test_rejects_empty_file(self):
        with self.assertRaises(EmptyFileError):
            validate_upload("resume.pdf", b"")

    def test_rejects_oversized_file(self):
        data = b"%PDF-" + b"0" * MAX_FILE_SIZE_BYTES  # one header + limit bytes -> over limit
        with self.assertRaises(FileTooLargeError):
            validate_upload("resume.pdf", data)

    def test_rejects_wrong_signature_for_pdf(self):
        with self.assertRaises(InvalidDocumentError):
            validate_upload("resume.pdf", b"just some plain text renamed to pdf")

    def test_rejects_wrong_signature_for_docx(self):
        with self.assertRaises(InvalidDocumentError):
            validate_upload("resume.docx", b"just some plain text renamed to docx")

    def test_ole_header_in_docx_mentions_password_or_legacy(self):
        data = bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 64
        with self.assertRaises(InvalidDocumentError) as ctx:
            validate_upload("resume.docx", data)
        self.assertIn("password", ctx.exception.user_message.lower())


# --------------------------------------------------------------------------- #
# PDF extraction
# --------------------------------------------------------------------------- #
class PdfExtractionTests(unittest.TestCase):
    def test_extracts_text_from_valid_pdf(self):
        result = extract_text_from_pdf(make_text_pdf(SAMPLE_LINES))
        self.assertIsInstance(result, ExtractionResult)
        self.assertEqual(result.file_type, "pdf")
        self.assertEqual(result.page_count, 1)
        for line in SAMPLE_LINES:
            self.assertIn(line, result.text)
        self.assertEqual(result.warnings, ())
        self.assertGreater(result.word_count, 10)

    def test_blank_pdf_is_reported_as_possibly_scanned_without_claiming_ocr(self):
        with self.assertRaises(NoExtractableTextError) as ctx:
            extract_text_from_pdf(make_blank_pdf())
        message = ctx.exception.user_message.lower()
        self.assertIn("scanned", message)
        self.assertIn("does not support ocr", message)

    def test_partially_blank_pdf_succeeds_with_warning_naming_the_page(self):
        result = extract_text_from_pdf(make_mixed_pdf())
        self.assertIn("Jane Sample", result.text)
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("2", result.warnings[0])

    def test_corrupted_pdf_gives_clear_error(self):
        garbage = b"%PDF-1.4\nthis is definitely not a real pdf structure"
        with self.assertRaises(InvalidDocumentError) as ctx:
            extract_text_from_pdf(garbage)
        self.assertIn("could not be read", ctx.exception.user_message)

    def test_password_protected_pdf_is_rejected_with_clear_error(self):
        data = make_encrypted_pdf("correct-horse", "owner-secret")
        with self.assertRaises(PasswordProtectedError) as ctx:
            extract_text_from_pdf(data)
        self.assertIn("password", ctx.exception.user_message.lower())

    def test_pdf_with_blank_user_password_still_opens(self):
        # Common real-world case: "encrypted" only to restrict printing/copying.
        data = make_encrypted_pdf("", "owner-secret")
        result = extract_text_from_pdf(data)
        self.assertIn("Jane Sample", result.text)

    def test_too_many_pages_is_rejected(self):
        with self.assertRaises(FileTooLargeError):
            extract_text_from_pdf(make_blank_pdf(pages=MAX_PDF_PAGES + 1))


# --------------------------------------------------------------------------- #
# DOCX extraction
# --------------------------------------------------------------------------- #
class DocxExtractionTests(unittest.TestCase):
    def test_extracts_paragraphs_in_order(self):
        result = extract_text_from_docx(make_docx(paragraphs=SAMPLE_LINES))
        self.assertEqual(result.file_type, "docx")
        self.assertIsNone(result.page_count)
        positions = [result.text.index(line) for line in SAMPLE_LINES]
        self.assertEqual(positions, sorted(positions))

    def test_extracts_table_text_and_keeps_reading_order(self):
        data = make_docx(
            paragraphs=["Intro paragraph that appears before the table starts here"],
            table_rows=[["Skills", "Python, SQL, Excel"], ["Tools", "Git, VS Code, Streamlit"]],
        )
        # add a paragraph after the table too
        document = Document(io.BytesIO(data))
        document.add_paragraph("Closing paragraph that appears after the table ends")
        buffer = io.BytesIO()
        document.save(buffer)

        text = extract_text_from_docx(buffer.getvalue()).text
        self.assertIn("Skills | Python, SQL, Excel", text)
        self.assertIn("Tools | Git, VS Code, Streamlit", text)
        self.assertLess(text.index("Intro paragraph"), text.index("Skills |"))
        self.assertLess(text.index("Tools |"), text.index("Closing paragraph"))

    def test_merged_cells_are_not_duplicated(self):
        document = Document()
        document.add_paragraph("Header line with enough letters to count as meaningful text")
        table = document.add_table(rows=1, cols=2)
        merged = table.cell(0, 0).merge(table.cell(0, 1))
        merged.text = "MergedCellText unique to this test and written once only"
        buffer = io.BytesIO()
        document.save(buffer)
        text = extract_text_from_docx(buffer.getvalue()).text
        self.assertEqual(text.count("MergedCellText"), 1)

    def test_extracts_header_text(self):
        data = make_docx(
            paragraphs=SAMPLE_LINES, header_text="Header Name Fictional | fictional@example.com"
        )
        text = extract_text_from_docx(data).text
        self.assertIn("fictional@example.com", text)

    def test_empty_docx_is_rejected_as_no_text(self):
        with self.assertRaises(NoExtractableTextError):
            extract_text_from_docx(make_docx())

    def test_whitespace_only_docx_is_rejected_as_no_text(self):
        with self.assertRaises(NoExtractableTextError):
            extract_text_from_docx(make_docx(paragraphs=["   ", "\t", ""]))

    def test_garbage_after_zip_header_is_invalid(self):
        with self.assertRaises(InvalidDocumentError):
            extract_text_from_docx(b"PK\x03\x04 this is not really a zip archive")

    def test_valid_zip_that_is_not_a_docx_is_invalid(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("notes.txt", "hello")
        with self.assertRaises(InvalidDocumentError):
            extract_text_from_docx(buffer.getvalue())

    def test_zip_bomb_is_rejected_before_parsing(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"\x00" * (51 * 1024 * 1024))
        data = buffer.getvalue()
        self.assertLess(len(data), MAX_FILE_SIZE_BYTES)  # small upload, huge when unzipped
        with self.assertRaises(FileTooLargeError):
            extract_text_from_docx(data)


# --------------------------------------------------------------------------- #
# End-to-end through the public entry point
# --------------------------------------------------------------------------- #
class ProcessResumeTests(unittest.TestCase):
    def test_pdf_end_to_end(self):
        result = process_resume("my_resume.pdf", make_text_pdf(SAMPLE_LINES))
        self.assertEqual(result.file_type, "pdf")
        self.assertIn("Python", result.text)

    def test_docx_end_to_end(self):
        result = process_resume("my_resume.docx", make_docx(paragraphs=SAMPLE_LINES))
        self.assertEqual(result.file_type, "docx")
        self.assertIn("Python", result.text)

    def test_renamed_text_file_is_rejected(self):
        with self.assertRaises(InvalidDocumentError):
            process_resume("fake.pdf", b"plain text pretending to be a pdf")

    def test_every_failure_is_a_document_processing_error_with_a_message(self):
        from modules.document_processing import DocumentProcessingError

        bad_inputs = [
            ("a.txt", b"x"),
            ("a.pdf", b""),
            ("a.pdf", b"%PDF-1.4 broken"),
            ("a.docx", b"PK\x03\x04 broken"),
            ("a.pdf", make_blank_pdf()),
        ]
        for name, data in bad_inputs:
            with self.subTest(name=name, size=len(data)):
                with self.assertRaises(DocumentProcessingError) as ctx:
                    process_resume(name, data)
                self.assertTrue(ctx.exception.user_message.strip())


# --------------------------------------------------------------------------- #
# Text cleaning
# --------------------------------------------------------------------------- #
class CleanTextTests(unittest.TestCase):
    def test_removes_control_chars_and_nbsp_and_normalises_newlines(self):
        raw = "Line one\x00  \r\nLine\u00a0two\rLine three\x0b"
        self.assertEqual(clean_text(raw), "Line one\nLine two\nLine three")

    def test_collapses_excess_blank_lines(self):
        self.assertEqual(clean_text("a\n\n\n\n\nb"), "a\n\nb")

    def test_empty_and_whitespace_input(self):
        self.assertEqual(clean_text(""), "")
        self.assertEqual(clean_text("  \n\t\n "), "")


# --------------------------------------------------------------------------- #
# Privacy
# --------------------------------------------------------------------------- #
class PrivacyTests(unittest.TestCase):
    def _capture_logs(self):
        handler = _ListHandler()
        root = logging.getLogger()
        previous_level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)

        def restore():
            root.removeHandler(handler)
            root.setLevel(previous_level)

        self.addCleanup(restore)
        return handler

    def test_document_content_is_never_logged_on_success(self):
        handler = self._capture_logs()
        lines = SAMPLE_LINES + [f"Secret detail {SECRET_MARKER} for privacy test"]
        process_resume("r.pdf", make_text_pdf(lines))
        process_resume("r.docx", make_docx(paragraphs=lines))
        self.assertNotIn(SECRET_MARKER, " ".join(handler.messages))

    def test_document_content_is_never_logged_or_shown_on_failure(self):
        handler = self._capture_logs()
        corrupted = f"%PDF-1.4 {SECRET_MARKER} not a real pdf".encode()
        with self.assertRaises(InvalidDocumentError) as ctx:
            process_resume("r.pdf", corrupted)
        self.assertNotIn(SECRET_MARKER, " ".join(handler.messages))
        self.assertNotIn(SECRET_MARKER, ctx.exception.user_message)
        self.assertNotIn(SECRET_MARKER, str(ctx.exception))

    def test_nothing_is_written_to_disk(self):
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as workdir:
            os.chdir(workdir)
            try:
                process_resume("r.pdf", make_text_pdf(SAMPLE_LINES))
                process_resume("r.docx", make_docx(paragraphs=SAMPLE_LINES))
                with self.assertRaises(InvalidDocumentError):
                    process_resume("r.pdf", b"%PDF-1.4 broken")
                self.assertEqual(os.listdir(workdir), [])
            finally:
                os.chdir(original_cwd)

    def test_result_object_does_not_retain_original_bytes_or_filename(self):
        result = process_resume("private_name.pdf", make_text_pdf(SAMPLE_LINES))
        self.assertEqual(
            set(result.__dataclass_fields__), {"text", "file_type", "page_count", "warnings"}
        )


if __name__ == "__main__":
    unittest.main()
