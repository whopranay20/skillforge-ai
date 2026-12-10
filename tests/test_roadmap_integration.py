from io import BytesIO
from pathlib import Path

import pytest
import streamlit as st
from docx import Document
from streamlit.testing.v1 import AppTest

from modules.career_roadmap import list_careers

APP = Path(__file__).resolve().parents[1] / "app.py"
UPLOAD = "pages/1_Resume_Upload.py"
ANALYZER = "pages/2_Skills_Analyzer.py"
ROADMAP = "pages/3_Career_Roadmap.py"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GIT_EVIDENCE = "Hosted monthly reports on GitHub."
EXCEL_EVIDENCE = "Tracked team supplies in Google Sheets."
PRIVATE_TEXT = "Synthetic candidate reference 793004"
RESUME = f"Projects\n{GIT_EVIDENCE}\n{EXCEL_EVIDENCE}\n{PRIVATE_TEXT}"
ROLE = "Python Developer"


@pytest.fixture
def app():
    return AppTest.from_file(str(APP), default_timeout=30).run()


def open_page(app, page):
    app.switch_page(page).run()
    assert not app.exception


def upload_resume(app, name="resume.docx", text=RESUME):
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    data = buffer.getvalue()
    app.file_uploader[0].set_value((name, data, MIME_DOCX)).run()
    assert not app.exception
    assert not app.error
    return data


def metric(app, label):
    return next(item.value for item in app.metric if item.label == label)


def readiness_checkbox(app):
    return next(checkbox for checkbox in app.checkbox if checkbox.key.endswith("::ready:skills-in-context"))


def test_empty_roadmap_and_all_roles_with_private_export(app, monkeypatch):
    open_page(app, ROADMAP)
    assert any("Upload a resume" in notice.value for notice in app.info)
    assert app.get("page_link")[0].proto.label == "Go to Resume Upload"
    assert not app.selectbox

    open_page(app, UPLOAD)
    upload_resume(app)
    captured = []
    real_download_button = st.download_button

    def capture_download(*args, **kwargs):
        captured.append(kwargs["data"])
        return real_download_button(*args, **kwargs)

    monkeypatch.setattr(st, "download_button", capture_download)
    open_page(app, ROADMAP)
    assert tuple(app.selectbox[0].options) == list_careers()
    for role in list_careers():
        app.selectbox[0].select(role).run()
        assert not app.exception
        assert not app.error
        assert len(app.tabs) == 7
        assert captured[-1].startswith(f"# SkillForge AI Career Roadmap: {role}")
        assert PRIVATE_TEXT not in captured[-1]
        assert GIT_EVIDENCE not in captured[-1]
        assert EXCEL_EVIDENCE not in captured[-1]

    readiness_checkbox(app).check().run()
    assert "[x]" in captured[-1]
    assert app.get("download_button")


def test_confirmations_and_progress_follow_reviewed_resume(app):
    open_page(app, UPLOAD)
    upload_resume(app)
    open_page(app, ANALYZER)
    app.selectbox[0].select("Software Development").run()
    app.multiselect[0].select("Git").run()
    assert metric(app, "Skills detected") == "1"

    open_page(app, ROADMAP)
    app.selectbox[0].select(ROLE).run()
    assert app.multiselect[0].value == ["Git"]
    readiness_checkbox(app).check().run()
    assert metric(app, "Roadmap progress") != "0%"

    app.selectbox[0].select("Data Analyst").run()
    assert metric(app, "Roadmap progress") == "0%"
    app.multiselect[0].select("Excel").run()
    app.selectbox[0].select(ROLE).run()
    assert readiness_checkbox(app).value
    assert app.multiselect[0].value == ["Git"]
    app.multiselect[0].unselect("Git").run()

    open_page(app, ANALYZER)
    app.selectbox[0].select("Software Development").run()
    assert app.multiselect[0].value == []
    assert metric(app, "Skills detected") == "0"
    app.multiselect[0].select("Git").run()

    open_page(app, UPLOAD)
    app.text_area[0].set_value(RESUME.replace(PRIVATE_TEXT, "Revised contact line")).run()
    open_page(app, ROADMAP)
    assert app.multiselect[0].value == ["Git"]
    assert readiness_checkbox(app).value

    open_page(app, UPLOAD)
    changed_evidence = RESUME.replace(GIT_EVIDENCE, "Shared release notes through GitHub.")
    app.text_area[0].set_value(changed_evidence).run()
    open_page(app, ROADMAP)
    assert app.multiselect[0].options == ["Git"]
    assert app.multiselect[0].value == []
    assert readiness_checkbox(app).value
    app.selectbox[0].select("Data Analyst").run()
    assert app.multiselect[0].value == ["Excel"]
    app.selectbox[0].select(ROLE).run()
    next(button for button in app.button if button.label == "Reset progress for this career").click().run()
    assert metric(app, "Roadmap progress") == "0%"
    assert not readiness_checkbox(app).value


@pytest.mark.parametrize("action", ["replace", "invalid", "remove", "clear"])
def test_changed_upload_discards_previous_confirmations_and_progress(app, action):
    open_page(app, UPLOAD)
    original_data = upload_resume(app)
    open_page(app, ROADMAP)
    app.selectbox[0].select(ROLE).run()
    app.multiselect[0].select("Git").run()
    readiness_checkbox(app).check().run()
    assert app.multiselect[0].value == ["Git"]
    assert readiness_checkbox(app).value

    open_page(app, UPLOAD)
    if action == "replace":
        upload_resume(app, "replacement.docx", RESUME.replace(PRIVATE_TEXT, "A different document"))
    else:
        if action == "invalid":
            app.file_uploader[0].set_value(("renamed.txt", original_data, "text/plain")).run()
            assert app.error
        elif action == "remove":
            next(button for button in app.button if button.label == "Remove resume data").click().run()
        else:
            app.file_uploader[0].set_value(("resume.docx", original_data, MIME_DOCX)).run()
            app.file_uploader[0].clear().run()

        open_page(app, ROADMAP)
        assert not app.selectbox
        open_page(app, UPLOAD)
        upload_resume(app, "new-resume.docx")

    open_page(app, ROADMAP)
    assert app.selectbox[0].value == ROLE
    assert app.multiselect[0].options == ["Git"]
    assert app.multiselect[0].value == []
    assert metric(app, "Roadmap progress") == "0%"
    assert not readiness_checkbox(app).value
