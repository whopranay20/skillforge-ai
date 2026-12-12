"""Career Roadmap for the reviewed resume in the current browser session."""

import logging

import streamlit as st

from modules.career_roadmap import (
    IMPORTANCE_LABEL,
    PHASE_TITLES,
    STATUS_MISSING,
    STATUS_USER_CONFIRMED,
    STATUS_VERIFY,
    PhasePlan,
    ProgressSummary,
    Roadmap,
    RoadmapError,
    RoadmapItem,
    build_roadmap,
    item_progress,
    list_careers,
    roadmap_to_markdown,
    summarize_progress,
)
from modules.occupation_catalog import OCCUPATIONS
from modules.profession_ui import render_occupation_roadmap
from modules.resume_session import completed_roadmap_tasks, confirmed_resume_skills, get_resume_text
from modules.ui_common import render_skill_confirmation

logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Career Roadmap | SkillForge AI",
    page_icon="🗺️",
    layout="wide",
)

_CAREER_KEY = "roadmap_career"
_CAREER_WIDGET = "roadmap_career_widget"


def _remember_task(career: str, task_id: str, key: str) -> None:
    completed = completed_roadmap_tasks(career)
    if st.session_state[key]:
        completed.add(task_id)
    else:
        completed.discard(task_id)


def _reset_progress(career: str) -> None:
    completed_roadmap_tasks(career).clear()


def _task_checkbox(career: str, task_id: str, label: str, completed: set[str]) -> None:
    key = f"chk::{career}::{task_id}"
    st.session_state[key] = task_id in completed
    st.checkbox(label, key=key, on_change=_remember_task, args=(career, task_id, key))


def _render_summary(roadmap: Roadmap, percent: int) -> None:
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Resume coverage", f"{roadmap.coverage}%", help="Skills found or confirmed by you, divided by all target skills in this roadmap.")
    col2.metric("Skills found", len(roadmap.have_items))
    col3.metric("Needs your review", len(roadmap.verify_items))
    col4.metric("Missing", len(roadmap.missing_items))
    col5.metric("Roadmap progress", f"{percent}%", help="Ticked tasks divided by all tasks in the four phases.")


def _render_overview(career: str, roadmap: Roadmap) -> None:
    st.subheader(roadmap.career)
    st.write(roadmap.summary)

    st.markdown("#### Start here")
    if roadmap.start_here:
        st.caption("Ordered by phase, then priority. A skill is held back until its prerequisites are done.")
        for item in roadmap.start_here:
            with st.container(border=True):
                st.markdown(f"**{item.skill}** · {item.priority} priority")
                st.write(item.objective)
    else:
        st.success(
            "Based on your resume, no target skills need work for this career. "
            "Head to the Career readiness and Projects tabs to turn your skills into evidence."
        )

    st.markdown("#### Your skills against this career")
    col_have, col_verify, col_missing = st.columns(3)
    with col_have:
        st.markdown("##### ✅ Found in your resume")
        if roadmap.have_items:
            for item in roadmap.have_items:
                note = " (confirmed by you)" if item.status == STATUS_USER_CONFIRMED else ""
                st.write(f"• {item.skill}{note}")
        else:
            st.write("No target skills were found yet.")
    with col_verify:
        st.markdown("##### ⚠️ Needs your review")
        unconfirmed = roadmap.verify_items
        if unconfirmed:
            for item in unconfirmed:
                st.write(f"• **{item.skill}**: {item.analysis_note}")
        else:
            st.write("Nothing to review.")
    with col_missing:
        st.markdown("##### 📚 Missing")
        if roadmap.missing_items:
            for item in roadmap.missing_items:
                st.write(f"• {item.skill} ({item.priority} priority)")
        else:
            st.write("No target skills are missing.")

    uncertain_skills = [
        item.skill for item in roadmap.items if item.status in (STATUS_VERIFY, STATUS_USER_CONFIRMED)
    ]
    render_skill_confirmation(uncertain_skills, key=f"confirm::{career}")

    with_evidence = [i for i in roadmap.items if i.evidence and i.status != STATUS_MISSING]
    if with_evidence:
        with st.expander("Where these skills were found in your resume"):
            for item in with_evidence:
                first = item.evidence[0]
                where = f" [in {first.section}]" if first.section else ""
                st.text(f"{item.skill}: \u201c{first.snippet}\u201d{where}")

    with st.expander("How is this roadmap generated?"):
        st.markdown(
            "The roadmap uses the same skill matcher as the Skills Analyzer.\n\n"
            "- **Status:** each target skill is *found*, *needs review* (mentioned only indirectly, "
            "negatively or as a learning goal) or *missing*.\n"
            "- **Priority:** importance (core 3, important 2, supporting 1) plus 1 if another unfinished skill "
            "depends on it. A score of 3 or more is High, 2 is Medium, 1 is Low.\n"
            "- **Order:** phase first, then priority, always placing prerequisites before the skills that need them.\n"
            "- **Content:** each career path includes curated learning tasks and projects."
        )


def _render_item(career: str, item: RoadmapItem, completed: set[str], expanded: bool) -> None:
    done, total = item_progress(item, completed)
    label = f"{item.skill} \u00b7 {item.priority} priority \u00b7 {done}/{total} steps done"
    with st.expander(label, expanded=expanded):
        st.badge(IMPORTANCE_LABEL[item.importance], color="gray")
        if item.status == STATUS_VERIFY:
            st.badge("Verify first", color="orange")

        st.markdown(f"**Why it is prioritised.** {item.reason}")
        if item.blocked_by:
            st.info(f"Best done after: {', '.join(item.blocked_by)}.")
        st.markdown(f"**Learning objective.** {item.objective}")
        st.markdown("**Recommended activities**")
        for activity in item.activities:
            st.markdown(f"- {activity}")
        st.markdown(f"**Practical task.** {item.practical_task}")
        st.markdown("**Completion criteria.** Tick each one only when it is honestly true for you.")
        for task_id, text in zip(item.task_ids, item.completion_criteria):
            _task_checkbox(career, task_id, text, completed)


def _render_phase(career: str, phase: PhasePlan, completed: set[str], start_names: set[str]) -> None:
    st.markdown(f"**Goal.** {phase.goal}")
    if not phase.items:
        st.success(
            "Nothing to learn in this phase based on your resume. This only checks that skills are "
            "mentioned, so make sure you could demonstrate each one in an interview."
        )
        return
    for item in phase.items:
        _render_item(career, item, completed, expanded=item.skill in start_names)


def _render_readiness(career: str, phase: PhasePlan, completed: set[str]) -> None:
    st.markdown(f"**Goal.** {phase.goal}")
    group = None
    for task in phase.readiness_tasks:
        if task.group != group:
            group = task.group
            st.markdown(f"#### {group}")
        _task_checkbox(career, task.task_id, f"**{task.title}**", completed)
        st.caption(task.detail)


def _render_projects(career: str, roadmap: Roadmap, completed: set[str]) -> None:
    st.write(
        "Projects are listed from beginner to advanced. Each one shows which of your missing "
        "skills it would help you demonstrate."
    )
    suggested = roadmap.suggested_first_project
    for rec in roadmap.projects:
        project = rec.project
        with st.container(border=True):
            st.markdown(f"##### {project.title}")
            st.badge(project.level, color="gray")
            if rec is suggested:
                st.badge("Suggested first project", color="blue")
            st.write(project.description)
            if rec.gap_skills:
                st.markdown(f"**Helps you demonstrate (gaps):** {', '.join(rec.gap_skills)}")
            if rec.owned_skills:
                st.markdown(f"**Also showcases skills you already have:** {', '.join(rec.owned_skills)}")
            st.markdown("**Deliverables**")
            for deliverable in project.deliverables:
                st.markdown(f"- {deliverable}")
            _task_checkbox(career, rec.task_id, "I have built this project", completed)


def _render_progress(
    career: str, roadmap: Roadmap, completed: set[str], progress: ProgressSummary
) -> None:
    st.metric("Overall roadmap progress", f"{progress.percent}%", help="Ticked tasks across all four phases.")
    for row in progress.phases:
        title = f"Phase {row.phase}: {PHASE_TITLES[row.phase]}"
        if row.total == 0:
            st.caption(f"{title}: nothing to do")
            continue
        st.write(f"**{title}**: {row.done} of {row.total} tasks")
        st.progress(row.done / row.total)
    st.write(f"**Projects built:** {progress.projects_done} of {progress.projects_total}")

    st.info(
        "Ticking tasks does not change your resume coverage. After you build something, add it to your "
        "resume text on the Resume Upload page, then return here to see your coverage update."
    )

    slug = career.lower().replace(" ", "_")
    left, right = st.columns(2)
    with left:
        st.download_button(
            "Download roadmap (Markdown)",
            data=roadmap_to_markdown(roadmap, completed),
            file_name=f"skillforge_roadmap_{slug}.md",
            mime="text/markdown",
            help="Includes your roadmap, learning tasks, and progress.",
            on_click="ignore",
            width="stretch",
        )
    with right:
        st.button(
            "Reset progress for this career",
            on_click=_reset_progress,
            args=(career,),
            width="stretch",
        )
    st.caption("Progress lasts for this browser session. Download the roadmap to keep a copy.")


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #
def main() -> None:
    st.title("Career Roadmap")
    st.write("Choose a target role to see which skills to develop and what to build.")

    resume_text = get_resume_text()
    occupation = st.query_params.get("occupation")
    paths = ("SkillForge learning paths", "ESCO occupations")
    mode = st.radio(
        "Roadmap source", paths, horizontal=True,
        index=int(occupation in OCCUPATIONS),
    )
    if mode == paths[1]:
        render_occupation_roadmap(resume_text, occupation, demo=st.query_params.get("demo") == "1")
        return

    if not resume_text.strip():
        st.info("Upload a resume on the Resume Upload page first. Then return here to build your roadmap.")
        st.page_link("pages/1_Resume_Upload.py", label="Go to Resume Upload", icon="📄")
        st.stop()

    careers = list_careers()
    stored_career = st.session_state.get(_CAREER_KEY)
    if _CAREER_WIDGET not in st.session_state:
        st.session_state[_CAREER_WIDGET] = stored_career if stored_career in careers else careers[0]
    career = st.selectbox(
        "Target career path",
        careers,
        key=_CAREER_WIDGET,
        help="The roadmap compares your resume with the skills for this role.",
    )
    st.session_state[_CAREER_KEY] = career

    try:
        roadmap = build_roadmap(
            resume_text, career, confirmed_skills=confirmed_resume_skills()
        )
    except RoadmapError as exc:
        st.error(str(exc))
        st.stop()
    except Exception as exc:  # a bug, not a user mistake: stay calm and log the type only
        logger.error("Unexpected error while building the roadmap (%s)", type(exc).__name__)
        st.error("Something unexpected went wrong while building the roadmap. Please try again.")
        st.stop()

    completed = completed_roadmap_tasks(career)
    progress = summarize_progress(roadmap, completed)

    _render_summary(roadmap, progress.percent)
    st.caption("This roadmap uses keyword-based skill detection and curated learning plans.")

    start_names = {i.skill for i in roadmap.start_here}
    tabs = st.tabs([
        "Overview",
        "Phase 1 \u00b7 Foundation",
        "Phase 2 \u00b7 Intermediate",
        "Phase 3 \u00b7 Advanced",
        "Phase 4 \u00b7 Career readiness",
        "Projects",
        "Progress and export",
    ])
    with tabs[0]:
        _render_overview(career, roadmap)
    for tab, phase in zip(tabs[1:4], roadmap.phases[:3]):
        with tab:
            _render_phase(career, phase, completed, start_names)
    with tabs[4]:
        _render_readiness(career, roadmap.phases[3], completed)
    with tabs[5]:
        _render_projects(career, roadmap, completed)
    with tabs[6]:
        _render_progress(career, roadmap, completed, progress)


main()
