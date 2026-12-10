from pathlib import Path
from urllib.parse import parse_qs

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"
MATCHER = "pages/11_Job_Matcher.py"


def open_matcher():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    return app.switch_page(MATCHER).run()


def compare(app, job, resume=None):
    if resume is not None:
        app.text_area(key="comparison_resume").set_value(resume)
    app.text_area(key="comparison_job").set_value(job)
    return next(button for button in app.button if button.label == "Compare skills").click().run()


def test_home_one_click_demo_preserves_reviewed_resume_and_its_progress(monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLFORGE_DATA_DIR", str(tmp_path))
    reviewed_resume = "Built a searchable inventory with Java."
    confirmations = {"Git"}
    roadmap_progress = {"Data Analyst": {"skill:Excel:0"}}
    app = AppTest.from_file(str(APP), default_timeout=35)
    app.session_state["resume_text"] = reviewed_resume
    app.session_state["resume_skill_confirmations"] = confirmations
    app.session_state["resume_roadmap_progress"] = roadmap_progress
    app.run()

    link = next(element.proto for element in app.get("page_link") if element.proto.label == "Try demo")
    assert link.page == "Job_Matcher"
    query = parse_qs(link.query_string.lstrip("?"))
    assert query == {"demo": ["1"]}

    app.switch_page(MATCHER)
    app.query_params["demo"] = query["demo"][0]
    app.run()

    assert not app.exception
    assert not app.text_area
    assert (app.metric[0].label, app.metric[0].value) == ("Skill coverage", "3/5 (60%)")
    assert (app.metric[1].label, app.metric[1].value) == ("Current coverage", "3/5 (60%)")
    assert (app.metric[2].label, app.metric[2].value) == ("Hypothetical coverage", "4/5 (80%)")
    assert any(heading.value == "Preview Impact" for heading in app.subheader)
    assert any("regional drill-down" in element.value for element in app.markdown)
    progress = app.get("progress")[0].proto
    assert progress.value == 60
    assert progress.text == "3 evidenced of 5 recognized required skills"

    table = app.dataframe[0].value.set_index("Skill")
    assert table.loc["SQL", "Résumé evidence"].startswith("Wrote SQL queries")
    for skill in ("Power BI", "Tableau"):
        assert table.loc[skill, "Job text"].startswith(skill)
        assert table.loc[skill, "Résumé evidence"] == "Not evidenced in this résumé"

    assert app.session_state["resume_text"] == reviewed_resume
    assert app.session_state["resume_skill_confirmations"] == confirmations
    assert app.session_state["resume_roadmap_progress"] == roadmap_progress
    assert not (tmp_path / "career.sqlite3").exists()

    app.query_params.clear()
    app.run()
    assert app.text_area(key="comparison_resume").value == reviewed_resume


def test_aliases_count_once_and_related_resume_words_do_not_count():
    app = open_matcher()
    compare(app, "Required skills: SQL, PostgreSQL, Git.", "Used PostgreSQL. Hosted reports on GitHub.")

    assert not app.exception
    assert app.metric[0].value == "1/2 (50%)"
    table = app.dataframe[0].value.set_index("Skill")
    assert list(table.index) == ["SQL", "Git"]
    assert table.loc["Git", "Résumé evidence"] == "Not evidenced in this résumé"


def test_blank_inputs_and_unrecognized_job_requirements_have_no_score():
    app = open_matcher()
    compare(app, "")
    assert not app.exception
    assert "Enter both" in app.warning[0].value
    assert not app.metric

    compare(app, "Required: curiosity\nPreferred: Python", "Used Python.")
    assert not app.exception
    assert app.info[0].value == "Not enough information to score."
    assert not app.metric


def test_results_link_to_other_tools_only_for_the_reviewed_resume():
    app = AppTest.from_file(str(APP), default_timeout=35)
    reviewed_resume = "Used Python and SQL for monthly reports."
    app.session_state["resume_text"] = reviewed_resume
    app.run()
    app.switch_page(MATCHER).run()
    assert app.text_area(key="comparison_resume").value == reviewed_resume

    compare(app, "Python and SQL are required.")
    assert not app.exception
    assert app.metric[0].value == "2/2 (100%)"
    labels = [link.proto.label for link in app.get("page_link")]
    assert "Analyze reviewed resume" in labels
    assert "Build a career roadmap" in labels

    compare(app, "Required: SQL.", "Used NoSQL.")
    assert not app.exception
    assert app.metric[0].value == "0/1 (0%)"
    assert app.session_state["resume_text"] == reviewed_resume
    assert "Analyze reviewed resume" not in [link.proto.label for link in app.get("page_link")]
