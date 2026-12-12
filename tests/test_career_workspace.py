from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from modules.career_evidence import (
    DEMONSTRATED, GAP, PREFERRED, REQUIRED, TRANSFERABLE, UNKNOWN, analyze_role, draft_from_evidence,
)
from modules.career_planning import CAREERS, milestone_suggestions
from modules.career_store import Workspace, csv_report

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_local_records_round_trip_and_goal_deletion_clears_its_milestones(tmp_path):
    store = Workspace(tmp_path / "career.sqlite3")
    assert store.records() == []
    assert not store.path.exists()
    goal = store.save("goal", {"title": "Explore analyst roles"})
    task = store.save("task", {"title": "Practice SQL", "goal_id": goal, "position": 1})
    store.save("goal", {"title": "Prepare for analyst roles"}, goal)
    assert Workspace(store.path).records("goal")[0]["title"] == "Prepare for analyst roles"
    assert store.records("task")[0]["id"] == task
    store.delete("goal", goal)
    assert store.records() == []
    store.save("journal", {"title": "=HYPERLINK(test)", "reflection": "A note"})
    assert "'=HYPERLINK(test)" in csv_report(store.records("journal"))
    store.reset()
    assert store.records() == []


def test_job_priority_and_explicit_evidence_statuses():
    records = [
        {"kind": "skill", "title": "Excel", "evidence": "Reconciled event signups in Excel."},
        {"kind": "skill", "title": "Python", "evidence": ""},
    ]
    role = analyze_role(
        "Responsibilities:\nCoordinate records and publish a weekly summary.\n"
        "Required skills:\nExcel, SQL, Python, and Statistics\n"
        "Preferred: Data Visualization\nExperience: 2 years of relevant experience",
        records,
    )
    statuses = {item.skill: (item.priority, item.status) for item in role.requirements}
    assert statuses["Excel"] == (REQUIRED, DEMONSTRATED)
    assert statuses["SQL"] == (REQUIRED, TRANSFERABLE)
    assert statuses["Python"] == (REQUIRED, UNKNOWN)
    assert statuses["Statistics"] == (REQUIRED, GAP)
    assert statuses["Data Visualization"] == (PREFERRED, TRANSFERABLE)
    assert role.responsibilities == ("Coordinate records and publish a weekly summary.",)
    assert role.expectations == ("2 years of relevant experience",)
    assert next(item.evidence for item in role.requirements if item.skill == "Excel").endswith("Reconciled event signups in Excel.")


def test_posting_clauses_keep_their_own_priorities():
    result = analyze_role("Python is required. SQL is preferred.\nNice-to-have\nExcel", [])
    assert {item.skill: item.priority for item in result.requirements} == {
        "Python": REQUIRED, "SQL": PREFERRED, "Excel": PREFERRED,
    }


def test_learning_plan_respects_priority_time_and_current_tasks():
    goal = {"id": "goal", "title": "Prepare for analytics", "minutes": 60, "format": "Projects"}
    role = analyze_role("Required: SQL; Preferred: Python", [])
    existing = [{"skill": "SQL", "position": 4, "status": "Complete"}]
    suggestions = milestone_suggestions(goal, role.requirements, existing)
    assert len(suggestions) == 1
    _, task, _ = suggestions[0]
    assert (task["skill"], task["priority"], task["minutes"], task["position"]) == ("Python", "Optional", 30, 5)
    assert task["goal_id"] == "goal"
    assert "artifact" in task["practice"]
    assert "Operations Coordinator" in CAREERS


def test_draft_keeps_claims_inside_user_supplied_source():
    text = "Coordinated volunteer signups for a library project."
    draft = draft_from_evidence("Cover letter", text, "Operations Coordinator")
    assert text in draft
    assert "Operations Coordinator opportunity" in draft
    assert draft_from_evidence("Cover letter", "", "Operations Coordinator") == ""


def _control(widgets, label):
    return next(widget for widget in widgets if widget.label == label)


def test_profile_to_job_to_learning_plan_and_report(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLFORGE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SKILLFORGE_SESSION_ONLY", raising=False)
    get_option = st.get_option
    monkeypatch.setattr(st, "get_option", lambda name: "127.0.0.1" if name == "server.address" else get_option(name))
    app = AppTest.from_file(str(APP), default_timeout=45).run()
    assert not app.exception
    assert any(link.proto.label == "Add to Career Profile" for link in app.get("page_link"))

    app.switch_page("pages/5_Profile.py").run()
    _control(app.text_input, "Skill name").set_value("Excel")
    _control(app.text_area, "Example of how you used this skill (optional)").set_value("Reconciled volunteer signups in Excel.")
    _control(app.button, "Save skill").click().run()
    assert not app.exception
    assert Workspace().records("skill")[0]["title"] == "Excel"

    app.switch_page("pages/7_Opportunities.py").run()
    _control(app.text_area, "Paste a job description").set_value(
        "Responsibilities:\nPrepare weekly reports.\nRequired skills:\nExcel and SQL\nPreferred: Python"
    ).run()
    _control(app.button, "Analyze posting").click().run()
    assert not app.exception
    assert "Possible transferable match" in app.dataframe[0].value["Assessment"].tolist()
    _control(app.text_input, "Role title").set_value("Reporting Associate")
    _control(app.button, "Save opportunity").click().run()
    assert not app.exception
    assert Workspace().records("opportunity")[0]["title"] == "Reporting Associate"

    app.switch_page("pages/6_Career_Planning.py")
    app.query_params["view"] = "goals"
    app.run()
    _control(app.text_input, "Goal title").set_value("Practice reporting")
    _control(app.text_input, "Target role or skill").set_value("SQL")
    _control(app.button, "Save goal").click().run()
    assert not app.exception
    _control(app.button, "Add suggested milestones").click().run()
    assert not app.exception
    task = Workspace().records("task")[0]
    assert task["skill"] == "SQL"
    _control(app.selectbox, "Milestone to edit").set_value(task["id"]).run()
    _control(app.selectbox, "Milestone status").select("Complete")
    _control(app.button, "Save milestone").click().run()
    assert not app.exception
    assert Workspace().records("task")[0]["status"] == "Complete"

    app.switch_page("pages/10_Your_Data.py").run()
    assert not app.exception
    assert any("Practice reporting" in code.value for code in app.code)
    assert app.get("download_button")
