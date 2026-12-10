from pathlib import Path

import pytest

from modules.career_evidence import PREFERRED, REQUIRED
from modules.job_matcher import UNCLEAR, Coverage, match_job, preview_impact

SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"


def test_aliases_and_repeated_requirements_count_once():
    report = match_job(
        "I used PostgreSQL and Microsoft Excel to reconcile reports. Built charts in Microsoft PowerBI.",
        "Required skills:\nSQL, PostgreSQL, Power BI and Excel\nRequired: SQL\nPreferred: Tableau Public",
    )
    assert report.coverage == Coverage(3, 3)
    rows = {row.skill: row for row in report.skills}
    assert set(rows) == {"SQL", "Power BI", "Excel", "Tableau"}
    assert rows["SQL"].job_text == ("SQL, PostgreSQL, Power BI and Excel", "SQL")
    assert "PostgreSQL" in rows["SQL"].resume_snippet
    assert rows["Tableau"].priority == PREFERRED
    assert rows["Tableau"].resume_snippet is None
    assert preview_impact(report) is None


@pytest.mark.parametrize(
    "resume",
    ["I haven't used Tableau.", "I haven’t used Tableau.", "I have never used Tableau.", "I want to learn Tableau."],
)
def test_negated_or_aspirational_mention_is_not_evidence(resume):
    report = match_job(resume, "Required: Tableau")
    assert report.coverage == Coverage(0, 1)
    assert report.skills[0].resume_snippet is None


def test_a_separate_positive_example_can_count():
    report = match_job(
        "I haven't used Tableau Desktop. Built a chart in Tableau Public.",
        "Required: Tableau",
    )
    assert report.coverage == Coverage(1, 1)


def test_no_sql_substring_match_and_related_terms_do_not_count():
    assert match_job("Built a NoSQL prototype and hosted it on GitHub.", "Required: SQL and Git").coverage == Coverage(0, 2)
    assert match_job("Wrote SQL queries.", "Required: NoSQL").coverage is None


def test_preferred_and_unlabeled_evidence_cannot_raise_coverage():
    report = match_job(
        "Used Python and Tableau. Maintained an Excel report.",
        "Required: Python and SQL\nNice-to-have skills:\nTableau\nResponsibilities:\nMaintain an Excel report.",
    )
    assert report.coverage == Coverage(1, 2)
    assert {row.skill: row.priority for row in report.skills} == {
        "Python": REQUIRED, "SQL": REQUIRED, "Tableau": PREFERRED, "Excel": UNCLEAR,
    }


def test_conflicts_alternatives_and_examples_do_not_become_required():
    report = match_job("Used Python, Excel, SQL, and Tableau.", (
        "Required:\nTableau or Power BI\nExcel\nSQL and Power BI are preferred and required respectively.\n"
        "Preferred:\nExcel\nResponsibilities:\nUse tools such as Python."
    ))
    assert report.coverage is None
    assert all(row.priority == UNCLEAR for row in report.skills)


def test_no_score_when_only_preferred_or_unrecognized_skills_are_listed():
    report = match_job("Built a Tableau dashboard.", "Required: patience\nPreferred: Tableau")
    assert report.coverage is None
    assert report.skills[0].priority == PREFERRED
    assert preview_impact(report) is None


def test_demo_preview_is_hypothetical_and_preserves_current_evidence():
    resume = (SAMPLES / "resume.txt").read_text(encoding="utf-8")
    posting = (SAMPLES / "bi_internship.txt").read_text(encoding="utf-8")
    report = match_job(resume, posting)
    current = report.coverage
    assert current.label == "3/5 (60%)"
    assert {row.skill for row in report.skills if row.resume_snippet is None} == {"Power BI", "Tableau"}
    assert next(row.resume_snippet for row in report.skills if row.skill == "SQL").startswith("Wrote SQL queries")
    impact = preview_impact(report)
    assert impact.skill == "Power BI"
    assert "three KPIs" in impact.deliverable
    assert "regional drill-down" in impact.deliverable
    assert impact.hypothetical.label == "4/5 (80%)"
    assert report.coverage == current
    assert preview_impact(report) == impact


def test_no_project_is_invented_for_an_unsupported_skill():
    report = match_job("Prepared Python reports.", "Required: Java")
    assert report.coverage == Coverage(0, 1)
    assert preview_impact(report) is None


def test_illustrative_or_negated_job_mentions_remain_visible_but_unscored():
    report = match_job(
        "Used Excel.",
        "Required skills:\nA reporting tool, e.g. Power BI\nYou don't need Tableau\nExcel",
    )
    assert report.coverage == Coverage(1, 1)
    assert {row.skill: row.priority for row in report.skills} == {
        "Power BI": UNCLEAR, "Tableau": UNCLEAR, "Excel": REQUIRED,
    }
