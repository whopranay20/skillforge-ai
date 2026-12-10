import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.job_matcher import UNCLEAR, confirm_posting_skill, match_job, preview_impact
from modules.learning_resources import NO_COURSE, licensing_check, load_resources, resources_for
from modules.occupation_catalog import ESCO, OCCUPATIONS, demo_text

APP = Path(__file__).resolve().parents[1] / "app.py"
MATCHER = "pages/11_Job_Matcher.py"
ROADMAP = "pages/3_Career_Roadmap.py"


@pytest.mark.parametrize(
    ("role", "current", "preview", "gap", "provider"),
    [
        ("Data Analyst", "3/5 (60%)", "4/5 (80%)", "Power BI", "Microsoft Learn"),
        ("Sales Associate", "2/3 (67%)", "3/3 (100%)", "Product selection guidance", "Salesforce Trailhead"),
        ("Graphic Designer", "2/3 (67%)", "3/3 (100%)", "Adobe Illustrator", "Adobe Help Center"),
    ],
)
def test_real_streamlit_demo_roles(role, current, preview, gap, provider, monkeypatch, tmp_path):
    monkeypatch.setenv("SKILLFORGE_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(str(APP), default_timeout=35)
    original_resume = "Reviewed résumé that is independent of the demo."
    app.session_state["resume_text"] = original_resume
    app.run()
    app.switch_page(MATCHER)
    app.query_params["demo"] = "1"
    app.run()
    app.selectbox(key="matcher_demo_occupation").select(role).run()

    assert not app.exception
    assert [item.value for item in app.metric] == [current, current, preview]
    assert app.dataframe[0].value.set_index("Skill").loc[gap, "Résumé evidence"] == "Not evidenced in this résumé"
    assert any(provider in item.value for item in app.caption)
    assert any("Last checked" in item.value for item in app.caption)
    assert app.session_state["resume_text"] == original_resume
    link = next(item for item in app.get("page_link") if item.proto.label == "Open occupation roadmap")
    assert "demo=1" in link.proto.query_string
    assert not (tmp_path / "career.sqlite3").exists()


def test_esco_provenance_and_nontech_skill_evidence():
    assert (ESCO.release, ESCO.locale) == ("v1.2.0", "en")
    assert "European Commission" in ESCO.attribution
    sales = OCCUPATIONS["Sales Associate"]
    assert sales.label == "sales assistant"
    assert sales.uri.startswith("http://data.europa.eu/esco/occupation/")
    query = ESCO.source_record(sales.uri)
    assert "selectedVersion=v1.2.0" in query and "language=en" in query
    match = match_job(*demo_text(sales.name))
    guidance = next(item for item in match.skills if item.skill == "Product selection guidance")
    assert guidance.source_id == next(item.uri for item in sales.skills if item.name == guidance.skill)
    assert guidance.resume_snippet is None


def test_unknown_posting_phrase_needs_confirmation_and_keeps_its_own_evidence():
    text = "Museum Exhibit Technician\nRequired: object condition logging\nPreferred: frame packing"
    resume = "I haven't used object condition logging. I practised frame packing."
    assert match_job(resume, text).coverage is None
    chosen = confirm_posting_skill("object condition logging", text)
    revised = match_job(resume, text, confirmed=(chosen, "frame packing"))
    assert revised.coverage.label == "0/1 (0%)"
    assert revised.skills[0].resume_snippet is None
    assert revised.skills[0].user_confirmed and revised.skills[0].source_id is None
    assert preview_impact(revised) is None
    assert revised.skills[1].resume_snippet
    assert match_job("Used object condition logging on 20 exhibits.", text, confirmed=(chosen,)).coverage.label == "1/1 (100%)"
    unsure = match_job(resume, "Object condition logging may be useful.", confirmed=(chosen,))
    assert unsure.coverage is None
    assert unsure.skills[0].priority == UNCLEAR
    with pytest.raises(ValueError, match="as it appears"):
        confirm_posting_skill("museum installation", text)
    with pytest.raises(ValueError, match="overlaps"):
        confirm_posting_skill("condition logging", text, (chosen,))
    with pytest.raises(ValueError, match="overlaps"):
        confirm_posting_skill("PostgreSQL", "Required: PostgreSQL and SQL")


@pytest.mark.parametrize("resume", [
    "Enrolled in a Power BI course.",
    "Signed up for a course on Power BI.",
    "Completed Power BI training.",
    "Completed a course in Power BI.",
])
def test_training_alone_does_not_count_as_job_evidence(resume):
    job = "Required: Power BI"
    comparison = match_job(resume, job)
    assert comparison.coverage.label == "0/1 (0%)"
    assert preview_impact(comparison).hypothetical.label == "1/1 (100%)"
    evidenced = match_job(resume + "\nBuilt a Power BI dashboard from store data.", job)
    assert evidenced.coverage.label == "1/1 (100%)"
    assert evidenced.skills[0].resume_snippet.startswith("Built")


def test_unknown_job_and_missing_course_in_real_streamlit():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    app.switch_page(MATCHER).run()
    app.text_area(key="comparison_resume").set_value("Documented new exhibits.")
    app.text_area(key="comparison_job").set_value("Museum Exhibit Technician\nRequired: object condition logging")
    next(button for button in app.button if button.label == "Compare skills").click().run()
    assert not app.exception and not app.metric
    assert any("object condition logging" in frame.value.to_string() for frame in app.dataframe)

    next(field for field in app.text_input if field.label == "Exact skill phrase").set_value("object condition logging")
    next(button for button in app.button if button.label == "Confirm posting skill").click().run()
    assert not app.exception and app.metric[0].value == "0/1 (0%)"
    assert any(item.value == NO_COURSE for item in app.markdown)
    assert any("one small work sample" in item.value for item in app.markdown)

    app.text_area(key="comparison_job").set_value("Audio Archivist\nRequired: spectral repair")
    next(button for button in app.button if button.label == "Compare skills").click().run()
    assert not app.exception and not app.metric


def test_regulated_role_and_independent_preferences_in_real_streamlit():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    app.switch_page(MATCHER).run()
    app.text_area(key="comparison_resume").set_value("Prepared reports using SQL.")
    app.text_area(key="comparison_job").set_value("Registered nurse\nRequired: SQL\nCurrent professional registration required.")
    next(button for button in app.button if button.label == "Compare skills").click().run()
    assert not app.exception
    assert any("Licensing or registration may apply" in item.value for item in app.warning)
    assert not app.get("link_button")

    app.selectbox(key="matcher_country").select("United Kingdom").run()
    app.selectbox(key="matcher_language").select("Spanish").run()
    assert not app.exception and app.metric[0].value == "1/1 (100%)"
    assert app.selectbox(key="matcher_country").value == "United Kingdom"
    assert [item.proto.url for item in app.get("link_button")] == ["https://www.nmc.org.uk/registration/"]

    app.selectbox(key="matcher_country").select("India").run()
    assert app.selectbox(key="matcher_language").value == "Spanish"
    assert not app.get("link_button")
    assert any("No verified regulator link" in item.value for item in app.caption)


def test_occupation_roadmap_in_real_streamlit():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    app.switch_page(ROADMAP)
    app.query_params["occupation"] = "Sales Associate"
    app.query_params["demo"] = "1"
    app.run()
    assert not app.exception
    roles = app.dataframe[0].value.set_index("Skill")
    assert roles.loc["Active listening", "ESCO relationship"] == "Optional"
    assert "Operated a cash register" in roles.loc["Operate cash register", "Résumé evidence"]
    assert not app.metric
    assert any("Compare products in a customer role-play" in element.value for element in app.markdown)


def test_missing_or_unverified_course_link_is_excluded(tmp_path):
    source = tmp_path / "courses.json"
    source.write_text(json.dumps([{
        "skill": "Adobe Illustrator", "provider": "Example Provider", "title": "Unverified",
        "language": "English", "level": "Introductory", "access": "Unknown", "kind": "Learning resource",
        "checked_on": "2026-12-11",
    }]), encoding="utf-8")
    assert load_resources(source) == ()
    assert resources_for("Adobe Illustrator", "Spanish") == ()
    assert resources_for("Power BI", "Spanish")[0].language == "Spanish"
    assert not licensing_check("Software license management", "United Kingdom")
    assert licensing_check("Staff nurse", "United Kingdom").regulator == "Nursing and Midwifery Council"
    assert licensing_check("Registered nurse", "India").url is None
