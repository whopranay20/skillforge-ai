"""Widgets shared by the Skills Analyzer and Career Roadmap."""

import streamlit as st

from modules.resume_session import confirmed_resume_skills, update_skill_confirmations


def _save_confirmation_widget(key: str, options: list[str]) -> None:
    update_skill_confirmations(options, st.session_state[key])


def render_skill_confirmation(options: list[str], *, key: str) -> None:
    if not options:
        return

    confirmed = confirmed_resume_skills()
    st.session_state[key] = [skill for skill in options if skill in confirmed]
    st.multiselect(
        "Count these as skills I have",
        options=options,
        key=key,
        on_change=_save_confirmation_widget,
        args=(key, options),
        help="Select skills you can demonstrate in an interview or project.",
    )
