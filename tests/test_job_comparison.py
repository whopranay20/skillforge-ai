from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"

def open_matcher():
    app = AppTest.from_file(str(APP), default_timeout=35).run()
    return app.switch_page("pages/11_Job_Matcher.py").run()


def test_sample_comparison():
    app = open_matcher()
    app.button[0].click().run()

    samples = APP.parent / "sample_data"
    assert app.text_area[0].value == (samples / "resume.txt").read_text(encoding="utf-8")
    assert app.text_area[1].value == (samples / "job_description.txt").read_text(encoding="utf-8")

    app.button[1].click().run()

    assert not app.exception
    assert app.metric[0].label == "Match score"
    assert app.metric[0].value == "60%"
    assert [expander.label for expander in app.expander] == ["Python", "SQL", "Excel"]

    output = [element.value for element in app.markdown]
    progress = app.get("progress")[0].proto
    assert (progress.value, progress.text) == (60, "3 of 5 skills matched")
    assert any("distinct catalog skills" in element.value for element in app.caption)
    assert "**Statistics**" in output
    assert "**Data Visualization**" in output
    assert "**Practice Statistics**" in output
    assert "**Practice Data Visualization**" in output
    assert any("one hypothesis test" in text for text in output)
    assert any("4 charts" in text for text in output)


def test_aliases_count_once_and_related_resume_words_do_not_count():
    app = open_matcher()
    app.text_area[0].set_value("Used PostgreSQL. Hosted reports on GitHub.")
    app.text_area[1].set_value("Required skills: SQL, PostgreSQL, Git.")
    app.button[1].click().run()

    assert not app.exception
    assert app.metric[0].value == "50%"
    assert [expander.label for expander in app.expander] == ["SQL"]
    assert any(element.value == "**Git**" for element in app.markdown)


def test_blank_inputs_and_unrecognized_job_skills_have_no_score():
    app = open_matcher()
    app.button[1].click().run()

    assert not app.exception
    assert "Enter both" in app.warning[0].value
    assert not app.metric

    app.text_area[0].set_value("Used Python.")
    app.text_area[1].set_value("Help the team deliver results.")
    app.button[1].click().run()

    assert not app.exception
    assert "No skills from the SkillForge catalog" in app.warning[0].value
    assert not app.metric


def test_results_link_to_other_tools_only_for_the_reviewed_resume():
    app = AppTest.from_file(str(APP), default_timeout=25)
    reviewed_resume = "Used Python and SQL for monthly reports."
    app.session_state["resume_text"] = reviewed_resume
    app.run()
    app.switch_page("pages/11_Job_Matcher.py").run()

    assert app.text_area[0].value == reviewed_resume
    app.text_area[1].set_value("Python and SQL are required.")
    app.button[1].click().run()
    assert not app.exception
    assert app.metric[0].value == "100%"
    assert [link.proto.label for link in app.get("page_link")] == [
        "Review uploaded resume",
        "Explore Learning Hub",
        "Analyze reviewed resume",
        "Build a career roadmap",
    ]

    app.button[0].click().run()
    app.button[1].click().run()
    assert not app.exception
    assert app.metric[0].value == "60%"
    assert app.session_state["resume_text"] == reviewed_resume
    assert [link.proto.label for link in app.get("page_link")] == [
        "Review uploaded resume",
        "Explore Learning Hub",
        "Upload a resume for skill analysis and a career roadmap",
    ]
