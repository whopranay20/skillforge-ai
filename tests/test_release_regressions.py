from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from modules.career_evidence import UNKNOWN, UNSPECIFIED, analyze_role, posting_details
from modules.career_store import Workspace
from modules.job_matcher import UNCLEAR, match_job
from modules.resume_session import (
    MATCH_CONFIRMED_SKILLS, MATCH_JOB_INPUT, MATCH_RESUME_INPUT, MATCH_SUBMITTED,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
PROFILE = "pages/5_Profile.py"
DATA = "pages/10_Your_Data.py"
MATCHER = "pages/11_Job_Matcher.py"


def control(widgets, label):
    return next(widget for widget in widgets if widget.label == label)


@pytest.mark.parametrize("mode", ["explicit", "non-loopback"])
def test_session_workspace_is_isolated_from_other_browsers_and_disk(mode, monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLFORGE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SKILLFORGE_SESSION_ONLY", raising=False)
    if mode == "explicit":
        monkeypatch.setenv("SKILLFORGE_SESSION_ONLY", "1")
    else:
        get_option = st.get_option
        monkeypatch.setattr(st, "get_option", lambda name: "0.0.0.0" if name == "server.address" else get_option(name))

    disk = Workspace()
    disk.save("experience", {"title": "A local-only record"})
    first = AppTest.from_file(str(APP), default_timeout=35).run()
    first.switch_page(PROFILE).run()
    control(first.text_input, "Title").set_value("First browser test note")
    control(first.text_area, "What you did").set_value("Built a report using sample data.")
    control(first.button, "Save experience").click().run()
    first.switch_page(DATA).run()
    assert not first.exception
    assert any("First browser test note" in block.value for block in first.code)
    assert any("stored in memory" in block.value for block in first.markdown)

    second = AppTest.from_file(str(APP), default_timeout=35).run()
    second.switch_page(DATA).run()
    assert not second.exception
    assert not second.code

    second.text_input(key="career_reset").set_value("RESET").run()
    control(second.button, "Clear career records").click().run()
    assert not second.exception
    first.run()
    assert any("First browser test note" in block.value for block in first.code)
    assert [row["title"] for row in disk.records()] == ["A local-only record"]


def test_career_reset_clears_matcher_snapshot_and_prevents_redisplay(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLFORGE_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(str(APP), default_timeout=35)
    app.session_state["resume_text"] = "Wrote SQL queries for a school project."
    app.run()
    app.switch_page(MATCHER).run()
    app.text_area(key=MATCH_JOB_INPUT).set_value("Required: SQL and exhibit condition logging")
    control(app.button, "Compare skills").click().run()
    control(app.text_input, "Exact skill phrase").set_value("exhibit condition logging")
    control(app.button, "Confirm posting skill").click().run()
    assert app.metric[0].value == "1/2 (50%)"
    assert MATCH_SUBMITTED in app.session_state
    assert MATCH_CONFIRMED_SKILLS in app.session_state

    app.switch_page(DATA).run()
    app.text_input(key="career_reset").set_value("RESET").run()
    control(app.button, "Clear career records").click().run()
    assert not app.exception
    for key in ("resume_text", MATCH_RESUME_INPUT, MATCH_JOB_INPUT, MATCH_SUBMITTED, MATCH_CONFIRMED_SKILLS):
        assert key not in app.session_state

    app.switch_page(MATCHER).run()
    assert not app.exception and not app.metric
    assert not app.text_area(key=MATCH_RESUME_INPUT).value
    assert not app.text_area(key=MATCH_JOB_INPUT).value


def test_editing_reviewed_resume_invalidates_its_matcher_snapshot():
    app = AppTest.from_string(
        'from modules.resume_session import set_resume_text\n'
        'set_resume_text("Built a Python report for a portfolio.")'
    )
    previous = "Used SQL in a reporting project."
    app.session_state["resume_text"] = previous
    app.session_state[MATCH_RESUME_INPUT] = previous
    app.session_state[MATCH_SUBMITTED] = (previous, "Required: SQL")
    app.session_state[MATCH_CONFIRMED_SKILLS] = ()
    app.run()
    assert not app.exception
    assert MATCH_SUBMITTED not in app.session_state
    assert MATCH_RESUME_INPUT not in app.session_state


def test_posting_alternatives_and_conflicting_priorities_use_unclear_in_both_tools():
    posting = "Required: SQL or Python\nRequired: Excel\nPreferred: Excel"
    assert {item.priority for item in analyze_role(posting, []).requirements} == {UNSPECIFIED}
    result = match_job("Used SQL and Excel.", posting)
    assert result.coverage is None
    assert {item.priority for item in result.skills} == {UNCLEAR}
    assert "SQL or Python" in posting_details(posting)[UNSPECIFIED]


@pytest.mark.parametrize("wording", [
    "I haven't used Python.",
    "Completed a Python course.",
])
def test_inventoried_skill_with_no_work_evidence_is_not_demonstrated(wording):
    records = [{"kind": "skill", "title": "Python", "evidence": wording}]
    requirement = analyze_role("Required: Python", records).requirements[0]
    assert requirement.status == UNKNOWN
