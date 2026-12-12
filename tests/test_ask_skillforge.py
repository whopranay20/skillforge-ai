from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from streamlit.testing.v1 import AppTest

from modules.ask_skillforge import (
    ANYWHERE, CATALOG, FINISHING, FULL_FUNDING, INTERNSHIP, MASTER, REMOTE,
    allowed_resume_text, job_searches, programme_matches, programme_timeline,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
ANALYZER = "pages/2_Skills_Analyzer.py"
MATCHER = "pages/11_Job_Matcher.py"
RESUME = "Synthetic Person, student-fixture@example.invalid. Used SQL for local reports."


def widget(group, label):
    return next(item for item in group if item.label == label)


def click(app, label):
    widget(app.button, label).click().run()
    assert not app.exception
    return app


def open_results(page=ANALYZER):
    app = AppTest.from_file(str(APP), default_timeout=40)
    app.session_state["resume_text"] = RESUME
    app.run()
    app.switch_page(page)
    if page == MATCHER:
        app.query_params["demo"] = "1"
    app.run()
    assert not app.exception
    return app


def job_links(app):
    return [item.proto.url for item in app.get("link_button") if item.proto.label == "Open LinkedIn Jobs search"]


def test_resume_reader_is_only_called_with_permission():
    def read():
        raise AssertionError("Private résumé was accessed")
    assert allowed_resume_text(False, read) == ""
    assert allowed_resume_text(True, lambda: RESUME) == RESUME


def test_job_urls_are_allowlisted_and_do_not_depend_on_resume():
    choices = dict(target="Data Analyst", country="India", mode=REMOTE, experience=INTERNSHIP,
                   earliest=date(2027, 2, 1), deadline=date(2027, 6, 1))
    private = job_searches(**choices, resume_text=RESUME)
    generic = job_searches(**choices)
    assert [item.url for item in private] == [item.url for item in generic]
    assert any("mentions SQL" in item.fit for item in private)
    assert "2027-02-01" in private[0].next_action
    assert "2027-06-01" in private[0].next_action
    assert parse_qs(urlsplit(private[0].url).query) == {
        "keywords": ["Data Analyst Internship"], "location": ["India"], "f_WT": ["2"], "f_JT": ["I"],
    }
    unlisted = job_searches(**{**choices, "target": RESUME, "country": "Private person's address"})
    assert len(unlisted) == 1
    assert parse_qs(urlsplit(unlisted[0].url).query) == {"f_WT": ["2"], "f_JT": ["I"]}
    assert "custom role or region" in unlisted[0].next_action
    regional = job_searches(**{**choices, "country": "Finland"})
    assert len(regional) <= 3 and regional[-1].provider == "EURES"
    assert all("/jobs/view/" not in result.url for result in (*regional, *private))


def test_catalog_study_timing_budget_scope_and_degree_proof():
    programmes = programme_matches("data science", MASTER, ("Finland", "Belgium"))
    assert len(programmes) == 2
    ediss, deai = programmes
    assert ediss["degree_proof_deadline"] == "2027-07-30"
    assert any("after the listed" in item for item in programme_timeline(
        ediss, FINISHING, date(2027, 8, 1), FULL_FUNDING, date(2026, 12, 12),
    ))
    assert any("unverified" in item for item in programme_timeline(
        deai, FINISHING, date(2027, 6, 1), FULL_FUNDING, date(2026, 12, 12),
    ))
    assert any("has passed" in item for item in programme_timeline(
        ediss, FINISHING, None, FULL_FUNDING, date(2027, 1, 13),
    ))
    assert programme_matches("data science", MASTER, ("Japan",)) == []
    assert programme_matches("data science", "PhD", (ANYWHERE,)) == []
    assert programme_matches("furniture making", MASTER, (ANYWHERE,)) == []
    assert CATALOG["discovery"]["url"].startswith("https://www.eacea.ec.europa.eu/")


def test_real_streamlit_guided_remote_internship_and_consent():
    app = open_results()
    click(app, "What jobs fit me?")
    roles = [
        ("What role are you looking for?", "Data Analyst"),
        ("How would you like to work?", REMOTE),
        ("Where should we search?", "India"),
        ("What experience level should the search target?", INTERNSHIP),
    ]
    for index, (label, value) in enumerate(roles):
        visible = [item.label for item in app.selectbox]
        assert visible.count(label) == 1
        assert not any(future in visible for future, _ in roles[index + 1:])
        widget(app.selectbox, label).select(value)
        click(app, "Continue")
    assert [item.label for item in app.date_input] == ["Earliest date you can start"]
    app.date_input[0].set_value(date(2027, 2, 1))
    click(app, "Continue")
    assert [item.label for item in app.date_input] == ["Latest acceptable start date (hard deadline)"]
    app.date_input[0].set_value(date(2027, 1, 1))
    click(app, "Continue")
    assert any("on or after" in item.value for item in app.warning)
    app.date_input[0].set_value(date(2027, 6, 1))
    click(app, "Continue")
    urls = job_links(app)
    assert len(urls) == 3 and not app.date_input
    assert any("Gap to check" in item.value for item in app.markdown)
    assert not any("Your résumé mentions SQL" in item.value for item in app.markdown)
    widget(app.checkbox, "Use this résumé locally for this guidance").check().run()
    assert any("Your résumé mentions SQL" in item.value for item in app.markdown)
    assert job_links(app) == urls
    assert all("student-fixture" not in url and "Synthetic" not in url for url in urls)
    widget(app.checkbox, "Use this résumé locally for this guidance").uncheck().run()
    assert not any("Your résumé mentions SQL" in item.value for item in app.markdown)
    click(app, "Where should I study next?")
    click(app, "What jobs fit me?")
    assert job_links(app) == urls and not app.date_input


def test_real_streamlit_funded_masters_demo_and_work_guidance():
    app = open_results(MATCHER)
    click(app, "Where should I study next?")
    click(app, "Load fictional funded master’s example")
    output = "\n".join(item.value for item in app.markdown)
    assert "Engineering of Data-intensive Intelligent Software Systems (EDISS)" in output
    assert "Data Engineering and Artificial Intelligence (DEAI)" in output
    assert "30 July 2027 at 15:00 Helsinki time" in output
    assert "19 January 2027" in output
    assert "Eligibility unverified" in output
    assert "€1,400" in output
    assert not any("Use this résumé" in item.label for item in app.checkbox)
    assert any("Fictional demo answers" in item.value for item in app.caption)
    assert app.metric[0].value == "3/5 (60%)"
    widget(app.checkbox, "Can I work while studying?").check().run()
    assert not app.exception
    output = "\n".join(item.value for item in app.markdown)
    assert "https://migri.fi/en/information-for-students" in output
    assert "student-belgium_en" in output
    widget(app.selectbox, "Answer to edit").set_value("graduation").run()
    click(app, "Edit selected answer")
    assert [item.label for item in app.date_input] == ["Expected or actual graduation date"]
    app.date_input[0].set_value(date(2027, 8, 1))
    click(app, "Save answer")
    assert any("after the listed final degree document deadline" in item.value for item in app.info)


def test_real_streamlit_study_questions_collect_only_missing_preferences():
    app = open_results()
    click(app, "Where should I study next?")
    for label, value in (
        ("What field do you want to study?", "Data science"),
        ("What degree are you applying for?", MASTER),
    ):
        widget(app.selectbox, label).select(value)
        click(app, "Continue")
    app.text_input[0].set_value("Bachelor’s in Computer Science")
    click(app, "Continue")
    widget(app.selectbox, "Have you finished that degree?").select(FINISHING)
    click(app, "Continue")
    app.date_input[0].set_value(date(2027, 6, 1))
    click(app, "Continue")
    widget(app.multiselect, "Which countries would you study in?").set_value(["Finland", "Belgium"])
    click(app, "Continue")
    app.number_input[0].set_value(0)
    click(app, "Continue")
    widget(app.selectbox, "What funding do you need?").select(FULL_FUNDING)
    click(app, "Continue")
    output = "\\n".join(item.value for item in app.markdown)
    assert "Engineering of Data-intensive Intelligent Software Systems (EDISS)" in output
    assert "Data Engineering and Artificial Intelligence (DEAI)" in output
    assert "€0 annual tuition budget" in output
    assert not app.date_input and not app.number_input
    assert not any("Fictional demo answers" in item.value for item in app.caption)
