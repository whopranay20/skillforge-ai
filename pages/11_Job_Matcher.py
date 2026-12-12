"""Compare a job description with résumé evidence in the current workspace."""

import streamlit as st

from modules.ask_skillforge_ui import render_ask_skillforge, reset_resume_permission
from modules.career_evidence import PREFERRED, REQUIRED, posting_segments
from modules.career_forms import LEARNING, MATCHER, UPLOAD
from modules.job_matcher import UNCLEAR, JobMatch, confirm_posting_skill, match_job, preview_impact
from modules.occupation_catalog import OCCUPATIONS, demo_text
from modules.profession_ui import learning_preferences, render_esco_source, render_learning_steps, render_licensing
from modules.resume_session import (
    MATCH_CONFIRMED_SKILLS as CONFIRMED_SKILLS,
    MATCH_JOB_INPUT as JOB_INPUT,
    MATCH_RESUME_INPUT as RESUME_INPUT,
    MATCH_RESUME_LIMIT,
    MATCH_SUBMITTED as COMPARISON,
    get_resume_text,
)
ANALYZER_PAGE = "pages/2_Skills_Analyzer.py"
ROADMAP_PAGE = "pages/3_Career_Roadmap.py"


def render_match(result: JobMatch) -> None:
    current = result.coverage
    with st.container(border=True):
        if current:
            metric, detail = st.columns([1, 2], vertical_alignment="center")
            metric.metric("Skill coverage", current.label)
            with detail:
                st.progress(current.percent, text=f"{current.evidenced} evidenced of {current.required} recognized required skills")
        else:
            st.info("Not enough information to score.")
        st.caption(
            "Skill coverage counts each recognized required skill once. Direct, positive résumé mentions count as evidence. "
            "Preferred and unclear skills are shown for context."
        )

    for priority, title in ((REQUIRED, "Required skills"), (PREFERRED, "Preferred skills"), (UNCLEAR, "Unclear requirements")):
        st.subheader(title)
        rows = [
            {
                "Skill": item.skill,
                "Job text": "\n".join(item.job_text),
                "Skill source": item.source_id or ("Confirmed for this posting" if item.user_confirmed else "Local skill catalog"),
                "Résumé evidence": item.resume_snippet or "Not evidenced in this résumé",
            }
            for item in result.skills if item.priority == priority
        ]
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("No recognized skills in this group.")

    st.subheader("Preview Impact")
    impact = preview_impact(result)
    if impact is None:
        if current is None:
            st.info("Add clearly labeled required skills to check for a project opportunity.")
        elif current.evidenced == current.required:
            st.info("Your résumé provides evidence for every recognized required skill.")
        else:
            st.info("No portfolio project is available for the missing required skills in the local catalog.")
        return
    with st.container(border=True):
        st.markdown(f"**{impact.title}**")
        st.write(impact.deliverable)
        before, after = st.columns(2)
        before.metric("Current coverage", current.label)
        after.metric("Hypothetical coverage", impact.hypothetical.label)
        st.caption(
            f"The hypothetical score assumes you complete the project and document your {impact.skill} work in the résumé. "
            "Your current score reflects the résumé you compared. Enrollment and course completion do not add résumé evidence."
        )


def _required_gaps(result: JobMatch) -> tuple[str, ...]:
    return tuple(
        item.skill for item in result.skills
        if item.priority == REQUIRED and item.resume_snippet is None
    )


def _review_phrases(job: str, result: JobMatch, confirmed: tuple[str, ...]) -> None:
    recognized = {text for item in result.skills for text in item.job_text}
    with st.expander("Review unfamiliar skill phrases"):
        st.caption(
            "Review the posting lines if a skill is missing. Copy the exact skill phrase from a line "
            "to include it in this comparison. The posting supplies the priority and the résumé supplies the evidence."
        )
        rows = [
            {
                "Posting line": wording,
                "Priority in posting": priority,
                "Catalog recognition": "Has a recognized skill" if wording in recognized else "No recognized skill",
            }
            for _, priority, wording in posting_segments(job)
        ]
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        with st.form("confirm_posting_phrase", clear_on_submit=True):
            phrase = st.text_input("Exact skill phrase", max_chars=100)
            submitted = st.form_submit_button("Confirm posting skill")
        if submitted:
            try:
                label = confirm_posting_skill(phrase, job, confirmed)
            except ValueError as exc:
                st.warning(str(exc))
            else:
                st.session_state[CONFIRMED_SKILLS] = (*confirmed, label)
                st.rerun()
        if confirmed:
            st.caption("Confirmed for this comparison")
            st.text(", ".join(confirmed))
            if st.button("Clear confirmed posting skills"):
                st.session_state[CONFIRMED_SKILLS] = ()
                st.rerun()


def render_job_matcher() -> None:
    st.set_page_config(page_title="Job Description Matcher | SkillForge AI", page_icon="S", layout="wide")
    st.title("Job Description Matcher")

    country, language = learning_preferences("matcher")
    if st.query_params.get("demo") == "1":
        name = st.selectbox("Demo occupation", list(OCCUPATIONS), key="matcher_demo_occupation")
        st.caption("Fictional demo résumé and job posting.")
        resume, job = demo_text(name)
        result = match_job(resume, job)
        render_esco_source(OCCUPATIONS[name])
        render_match(result)
        render_learning_steps(_required_gaps(result), language)
        with st.expander("View fictional résumé and posting"):
            st.text(resume)
            st.text(job)
        st.page_link(ROADMAP_PAGE, label="Open occupation roadmap", query_params={"occupation": name, "demo": "1"})
        st.page_link(MATCHER, label="Compare your own résumé")
        render_ask_skillforge(lambda: resume, prefix=f"ask_matcher_demo_{name}")
        return

    st.write("Compare a job description with your reviewed résumé or paste text below.")
    reviewed_resume = get_resume_text()
    upload_label = "Review uploaded resume" if reviewed_resume.strip() else "Upload a PDF, DOCX, or TXT résumé"
    with st.container(horizontal=True, vertical_alignment="center"):
        st.page_link(MATCHER, label="Try demo", query_params={"demo": "1"})
        st.page_link(UPLOAD, label=upload_label)
        st.page_link(LEARNING, label="Explore Learning Hub")

    st.session_state.setdefault(RESUME_INPUT, reviewed_resume[:MATCH_RESUME_LIMIT])
    if len(reviewed_resume) > MATCH_RESUME_LIMIT:
        st.caption("The comparison prefilled the first 30,000 characters of your reviewed résumé.")
    with st.form("job_comparison"):
        left, right = st.columns(2)
        left.text_area("Resume text", key=RESUME_INPUT, placeholder="Paste your resume text", height=240, max_chars=MATCH_RESUME_LIMIT)
        right.text_area(
            "Job description",
            key=JOB_INPUT,
            placeholder="Paste the posting with its required and preferred skills",
            height=240,
            max_chars=12000,
        )
        submitted = st.form_submit_button("Compare skills", type="primary")
    if submitted:
        resume_text = st.session_state[RESUME_INPUT]
        job_text = st.session_state[JOB_INPUT]
        previous = st.session_state.get(COMPARISON)
        if previous is None or previous[0] != resume_text:
            reset_resume_permission("ask_matcher")
        if previous is None or previous[1] != job_text:
            st.session_state[CONFIRMED_SKILLS] = ()
        if not resume_text.strip() or not job_text.strip():
            st.session_state.pop(COMPARISON, None)
            st.warning("Enter both a resume and a job description to compare skills.")
            return
        st.session_state[COMPARISON] = (resume_text, job_text)

    comparison = st.session_state.get(COMPARISON)
    if comparison is None:
        render_ask_skillforge(get_resume_text, prefix="ask_matcher")
        return
    st.caption("Results reflect the last submitted comparison. Select Compare skills after editing either field.")
    resume_text, job_text = comparison
    confirmed = st.session_state.get(CONFIRMED_SKILLS, ())
    result = match_job(resume_text, job_text, confirmed=confirmed)
    licensing_flag = render_licensing(job_text, country)
    render_match(result)
    _review_phrases(job_text, result, confirmed)
    render_learning_steps(_required_gaps(result), language, licensing_flag=licensing_flag)
    render_esco_source()
    if reviewed_resume[:MATCH_RESUME_LIMIT].strip() == resume_text.strip():
        with st.container(horizontal=True):
            st.page_link(ANALYZER_PAGE, label="Analyze reviewed resume")
            st.page_link(ROADMAP_PAGE, label="Build a career roadmap")
    else:
        st.page_link(UPLOAD, label="Upload a resume for skill analysis and a career roadmap")

    render_ask_skillforge(lambda: resume_text, prefix="ask_matcher")


render_job_matcher()
