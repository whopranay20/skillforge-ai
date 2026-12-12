from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.document_processing import InvalidDocumentError, process_resume

APP = Path(__file__).resolve().parents[1] / "app.py"
RESUME = "Projects\r\nBuilt a regional sales dashboard using SQL and documented the validation with the project team.\r\n"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_plain_text_resume_preserves_content(encoding):
    result = process_resume("portfolio.TXT", RESUME.encode(encoding))
    assert result.text == RESUME.replace("\r\n", "\n").strip()
    assert result.file_type == "txt"
    assert result.page_count is None


@pytest.mark.parametrize("data", [b"%PDF-1.2 not text", b"PK\x03\x04not text", b"bad\xff", b"null\x00data"])
def test_plain_text_rejects_binary_content(data):
    with pytest.raises(InvalidDocumentError):
        process_resume("renamed.txt", data)


def test_plain_text_upload_reaches_resume_skills_analyzer():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    app.switch_page("pages/1_Resume_Upload.py").run()
    app.file_uploader[0].set_value(("portfolio.txt", RESUME.encode("utf-8"), "text/plain")).run()
    assert not app.exception and not app.error
    assert app.session_state["resume_text"].startswith("Projects\nBuilt")
    app.switch_page("pages/2_Skills_Analyzer.py").run()
    assert not app.exception
    assert any("SQL" in str(frame.value) for frame in app.dataframe)
