"""Streamlit interface for resume upload and text review (Stage 2).

All document logic lives in ``modules.document_processing``; this file only
handles widgets and session state.

Session-state keys (non-widget keys survive page navigation):
    resume_text         The reviewed/edited text. LATER STAGES SHOULD READ THIS KEY.
    resume_extraction   The ExtractionResult from the last successful upload.
    resume_source_digest  SHA-256 of the last processed upload.
    resume_source_name    Filename of the last processed upload.
    resume_error        Error message for the current upload, if any.

Privacy: the uploaded bytes are held only in a local variable while extracting.
Only the extracted text is kept in ``st.session_state`` (server memory for this
browser session). Nothing is written to disk.
"""

from __future__ import annotations

import hashlib
import logging

import streamlit as st

from modules.document_processing import (
    MAX_FILE_SIZE_MB,
    DocumentProcessingError,
    ExtractionResult,
    process_resume,
)
from modules.resume_session import RESUME_TEXT_KEY, clear_resume_session, set_resume_text

logger = logging.getLogger(__name__)

_K_RESULT = "resume_extraction"
_K_DIGEST = "resume_source_digest"
_K_FILENAME = "resume_source_name"
_K_ERROR = "resume_error"
_K_WIDGET = "resume_text_widget"  # widget state is dropped when the page is left
_K_UPLOADER_N = "resume_uploader_n"  # bumping this resets the file uploader


# --------------------------------------------------------------------------- #
# State helpers
# --------------------------------------------------------------------------- #
def _reset_resume_state() -> None:
    """Clear the upload and any decisions tied to it."""
    clear_resume_session()
    for key in (_K_RESULT, _K_DIGEST, _K_FILENAME, _K_ERROR, _K_WIDGET):
        st.session_state.pop(key, None)


def remove_reviewed_resume() -> None:
    """Callback for the 'Remove' button: clear data and reset the uploader."""
    _reset_resume_state()
    st.session_state[_K_UPLOADER_N] = st.session_state.get(_K_UPLOADER_N, 0) + 1


def _clear_removed_upload(key: str) -> None:
    """Clear the reviewed resume when the user empties the file picker."""
    if st.session_state.get(key) is None:
        _reset_resume_state()


def _reset_text_to_extraction() -> None:
    """Callback: discard the user's edits and restore the extracted text."""
    result = st.session_state.get(_K_RESULT)
    if result is not None:
        st.session_state[_K_WIDGET] = result.text
        set_resume_text(result.text)


def _handle_new_upload(filename: str, data: bytes, digest: str) -> None:
    """Run extraction for a newly uploaded file and store the outcome."""
    _reset_resume_state()
    st.session_state[_K_DIGEST] = digest
    st.session_state[_K_FILENAME] = filename
    try:
        with st.spinner("Extracting text..."):
            result = process_resume(filename, data)
    except DocumentProcessingError as exc:
        st.session_state[_K_ERROR] = exc.user_message
        return
    except Exception as exc:  # a bug, not a user mistake: stay calm, log type only
        logger.error("Unexpected error while processing upload (%s)", type(exc).__name__)
        st.session_state[_K_ERROR] = (
            "Something unexpected went wrong while reading this file. "
            "Please try a different file."
        )
        return

    st.session_state[_K_RESULT] = result
    set_resume_text(result.text)
    st.session_state[_K_WIDGET] = result.text


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def _render_review_panel(result: ExtractionResult) -> None:
    """Show summary metrics, warnings, and the editable extracted text."""
    # Widget state is dropped if the user visits another page; restore it.
    if _K_WIDGET not in st.session_state:
        st.session_state[_K_WIDGET] = st.session_state.get(RESUME_TEXT_KEY, result.text)
    current = st.session_state[_K_WIDGET]

    st.success(f"Text extracted from your {result.file_type.upper()} file.")

    col_type, col_pages, col_words, col_chars = st.columns(4)
    col_type.metric("File type", result.file_type.upper())
    col_pages.metric("Pages", result.page_count if result.page_count is not None else "n/a")
    col_words.metric("Words", f"{len(current.split()):,}")
    col_chars.metric("Characters", f"{len(current):,}")

    for warning in result.warnings:
        st.warning(warning)

    st.subheader("Review extracted text")
    st.caption(
        "Compare this with your original resume and fix anything that was read "
        "incorrectly. Your edits are what later steps will use. Extraction can "
        "scramble columns, tables, and special characters, so a quick check matters."
    )

    edited = st.text_area(
        "Extracted resume text (editable)",
        key=_K_WIDGET,
        height=450,
    )
    set_resume_text(edited)

    if not edited.strip():
        st.warning("The text box is empty. Use 'Restore extracted text' or upload your resume again.")

    left, right = st.columns(2)
    left.button(
        "Restore extracted text",
        on_click=_reset_text_to_extraction,
        disabled=(edited == result.text),
        help="Discard your edits and go back to the text as originally extracted.",
    )
    right.button(
        "Remove resume data",
        on_click=remove_reviewed_resume,
        help="Clears the reviewed resume, its matcher results and this session's roadmap selections.",
    )


def render_resume_upload_page() -> None:
    """Render the whole Resume Upload page."""
    st.title("Resume Upload")
    st.write(
        "Upload your résumé as a **PDF**, **DOCX**, or **TXT** file. SkillForge AI extracts "
        "the text so you can check it before anything else happens."
    )
    st.info(
        "**Privacy:** your file is processed in memory and is not saved to disk or "
        "written to logs. Running locally, it never leaves this computer. If this "
        "app is deployed on a server, the file is processed on that server."
    )

    uploader_key = f"resume_uploader_{st.session_state.get(_K_UPLOADER_N, 0)}"
    # No ``type=`` filter on purpose: our own validation gives clearer messages
    # (for example, for older .doc files) than the built-in rejection.
    uploaded = st.file_uploader(
        "Choose a resume file",
        key=uploader_key,
        on_change=_clear_removed_upload,
        args=(uploader_key,),
        help=f"PDF, DOCX, or TXT, up to {MAX_FILE_SIZE_MB} MB. Scanned (image-only) PDFs are not supported.",
    )

    if uploaded is not None:
        data = uploaded.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        previous_name = st.session_state.get(_K_FILENAME, uploaded.name)
        if digest != st.session_state.get(_K_DIGEST) or uploaded.name != previous_name:
            _handle_new_upload(uploaded.name, data, digest)
        else:
            st.session_state[_K_FILENAME] = uploaded.name
        error = st.session_state.get(_K_ERROR)
        if error:
            st.error(error)

    result = st.session_state.get(_K_RESULT)
    if result is not None:
        _render_review_panel(result)
    elif uploaded is None:
        st.caption("No resume loaded yet. Choose a file above to begin.")
