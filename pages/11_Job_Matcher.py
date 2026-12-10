from pathlib import Path

import streamlit as st

from modules.career_roadmap import SKILL_PLANS
from modules.resume_session import get_resume_text
from modules.skill_analysis import SKILL_CATALOG, CONFIRMED, UNCERTAIN, analyze_skills, coverage_percent

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"
RESUME_INPUT = "comparison_resume"
JOB_INPUT = "comparison_job"
UPLOAD_PAGE = "pages/1_Resume_Upload.py"
ANALYZER_PAGE = "pages/2_Skills_Analyzer.py"
ROADMAP_PAGE = "pages/3_Career_Roadmap.py"
LEARNING_PAGE = "pages/4_Learning_Hub.py"


def load_sample() -> None:
    st.session_state[RESUME_INPUT] = (SAMPLE_DIR / "resume.txt").read_text(encoding="utf-8")
    st.session_state[JOB_INPUT] = (SAMPLE_DIR / "job_description.txt").read_text(encoding="utf-8")


def render_job_matcher() -> None:
    st.set_page_config(page_title="SkillForge AI", page_icon="S", layout="wide")

    st.title("Job Matcher")
    st.write("Compare your resume with a job description and get a short plan for the skills to develop.")
    reviewed_resume = get_resume_text()
    upload_label = "Review uploaded resume" if reviewed_resume.strip() else "Upload a PDF or DOCX resume"
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("Load sample", on_click=load_sample)
        st.page_link(UPLOAD_PAGE, label=upload_label)
        st.page_link(LEARNING_PAGE, label="Explore Learning Hub")

    st.session_state.setdefault(RESUME_INPUT, reviewed_resume)
    with st.form("job_comparison"):
        left, right = st.columns(2)
        left.text_area("Resume text", key=RESUME_INPUT, placeholder="Paste your resume text", height=240)
        right.text_area(
            "Job description",
            key=JOB_INPUT,
            placeholder="Paste the job description, including skills and qualifications",
            height=240,
        )
        submitted = st.form_submit_button("Compare skills", type="primary")

    if not submitted:
        st.stop()

    resume_text = st.session_state[RESUME_INPUT]
    job_text = st.session_state[JOB_INPUT]
    if not resume_text.strip() or not job_text.strip():
        st.warning("Enter both a resume and a job description to compare skills.")
        st.stop()

    job_skills = [result.skill for result in analyze_skills(job_text, SKILL_CATALOG).confirmed]
    if not job_skills:
        st.warning("No skills from the SkillForge catalog were found in the job description.")
        st.stop()

    analysis = analyze_skills(resume_text, job_skills)
    matched = analysis.confirmed
    gaps = [result for result in analysis.results if result.status != CONFIRMED]
    total = len(job_skills)
    score = coverage_percent(len(matched), total)

    with st.container(border=True):
        score_column, detail_column = st.columns([1, 3], vertical_alignment="center")
        score_column.metric("Match score", f"{score}%")
        with detail_column:
            st.progress(score, text=f"{len(matched)} of {total} skills matched")
            st.caption(
                "Matched skills divided by the distinct catalog skills found in the job description, "
                "multiplied by 100 and rounded. Aliases count as the same skill."
            )

    left, right = st.columns(2)
    with left:
        st.subheader("Matched skills")
        if not matched:
            st.write("No matching skills found.")
        for result in matched:
            with st.expander(result.skill):
                for evidence in result.evidence:
                    st.text(evidence.snippet)

    with right:
        st.subheader("Missing skills")
        if not gaps:
            st.write("All detected job skills matched.")
        for result in gaps:
            st.markdown(f"**{result.skill}**")
            if result.status == UNCERTAIN:
                st.caption(result.reason)

    if gaps:
        st.subheader("What to practice next")
        for result in gaps[:3]:
            st.markdown(f"**Practice {result.skill}**")
            plan = SKILL_PLANS.get(result.skill)
            if plan:
                st.write(f"{plan.objective} {plan.practical_task}")
            else:
                st.write("Learn the basics, then build a small project that demonstrates this skill.")

    if reviewed_resume.strip() == resume_text.strip():
        with st.container(horizontal=True):
            st.page_link(ANALYZER_PAGE, label="Analyze reviewed resume")
            st.page_link(ROADMAP_PAGE, label="Build a career roadmap")
    else:
        st.page_link(UPLOAD_PAGE, label="Upload a resume for skill analysis and a career roadmap")


render_job_matcher()
