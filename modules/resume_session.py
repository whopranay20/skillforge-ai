"""Private session state for the active resume and decisions based on it."""

import streamlit as st

from modules.skill_analysis import analyze_skills

RESUME_TEXT_KEY = "resume_text"
MATCH_RESUME_LIMIT = 30000
MATCH_RESUME_INPUT = "comparison_resume"
MATCH_JOB_INPUT = "comparison_job"
MATCH_SUBMITTED = "comparison_submitted"
MATCH_CONFIRMED_SKILLS = "comparison_confirmed_posting_skills"
_CONFIRMATIONS_KEY = "resume_skill_confirmations"
_PROGRESS_KEY = "resume_roadmap_progress"


def get_resume_text() -> str:
    text = st.session_state.get(RESUME_TEXT_KEY, "")
    return text if isinstance(text, str) else ""


def confirmed_resume_skills() -> set[str]:
    return st.session_state.get(_CONFIRMATIONS_KEY, set())


def update_skill_confirmations(options: list[str], selected: list[str]) -> None:
    """Preserve decisions for skills outside the current page or role."""
    eligible = set(options)
    st.session_state[_CONFIRMATIONS_KEY] = (
        confirmed_resume_skills() - eligible
    ) | (eligible & set(selected))


def set_resume_text(text: str) -> None:
    previous_text = get_resume_text()
    if text == previous_text:
        return

    confirmed = confirmed_resume_skills()
    if confirmed:
        prior_evidence = {
            result.skill: result.evidence
            for result in analyze_skills(previous_text, confirmed).uncertain
        }
        st.session_state[_CONFIRMATIONS_KEY] = {
            result.skill
            for result in analyze_skills(text, prior_evidence).uncertain
            if result.evidence == prior_evidence[result.skill]
        }

    submitted = st.session_state.get(MATCH_SUBMITTED)
    previous_match_text = previous_text[:MATCH_RESUME_LIMIT]
    if submitted and submitted[0].strip() == previous_match_text.strip():
        st.session_state.pop(MATCH_SUBMITTED, None)
        st.session_state.pop(MATCH_CONFIRMED_SKILLS, None)
    if st.session_state.get(MATCH_RESUME_INPUT) == previous_match_text:
        st.session_state.pop(MATCH_RESUME_INPUT, None)
    st.session_state[RESUME_TEXT_KEY] = text


def completed_roadmap_tasks(career: str) -> set[str]:
    return st.session_state.setdefault(_PROGRESS_KEY, {}).setdefault(career, set())


def clear_resume_session() -> None:
    for key in (
        RESUME_TEXT_KEY, _CONFIRMATIONS_KEY, _PROGRESS_KEY,
        MATCH_RESUME_INPUT, MATCH_SUBMITTED, MATCH_CONFIRMED_SKILLS,
    ):
        st.session_state.pop(key, None)
