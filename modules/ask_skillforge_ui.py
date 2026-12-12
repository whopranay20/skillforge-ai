"""Guided job and study choices below an existing SkillForge results view."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable

import streamlit as st

from modules.ask_skillforge import (
    ANYWHERE, ANY_WORK_MODE, CATALOG, CHECKED_ON, COMPLETED, EURES_COUNTRIES, EXPERIENCE, FINISHING,
    FULL_FUNDING, INTERNSHIP, JOB_COUNTRIES, MASTER, NO_FUNDING, ONSITE, REMOTE, ROLES,
    STUDY_COUNTRIES, STUDY_FIELDS, TUITION_FUNDING, allowed_resume_text, budget_note,
    job_searches, programme_matches, programme_timeline, resume_skill_signals,
)


@dataclass(frozen=True)
class Question:
    key: str
    label: str
    kind: str
    choices: tuple[str, ...] = ()
    help: str | None = None


JOBS = (
    Question("target", "What role are you looking for?", "custom", tuple(ROLES)),
    Question("mode", "How would you like to work?", "choice", (REMOTE, ONSITE, ANY_WORK_MODE)),
    Question("country", "Where should we search?", "custom", (ANYWHERE, *JOB_COUNTRIES),
             "For remote work, choose where you want to work from or select No country preference."),
    Question("experience", "What experience level should the search target?", "choice", EXPERIENCE),
    Question("earliest", "Earliest date you can start", "date", help="Leave blank if your start date is flexible."),
    Question("deadline", "Latest acceptable start date (hard deadline)", "date", help="Leave blank if you have no hard deadline."),
)
STUDY = (
    Question("field", "What field do you want to study?", "custom", STUDY_FIELDS),
    Question("degree", "What degree are you applying for?", "choice", (MASTER, "Bachelor’s", "PhD", "Other degree")),
    Question("current_degree", "What are you studying or what degree did you last complete?", "text",
             help="For example, Bachelor’s in Computer Science. Leave out your name and institution if you prefer."),
    Question("degree_stage", "Have you finished that degree?", "choice", (FINISHING, COMPLETED, "No degree yet")),
    Question("graduation", "Expected or actual graduation date", "date", help="Leave blank if you do not know the date."),
    Question("countries", "Which countries would you study in?", "multiple",
             (ANYWHERE, *STUDY_COUNTRIES, "United Kingdom", "Germany", "Ireland", "Canada", "Australia", "United States")),
    Question("budget", "Maximum annual tuition budget (EUR)", "budget",
             help="Use 0 if you need a full tuition waiver. This excludes living expenses."),
    Question("funding", "What funding do you need?", "choice", (FULL_FUNDING, TUITION_FUNDING, NO_FUNDING)),
)
ANSWERS = {
    "jobs": dict(
        target="Data Analyst", mode=REMOTE, country="India", experience=INTERNSHIP,
        earliest=date(2027, 2, 1), deadline=date(2027, 6, 1),
    ),
    "study": dict(
        field="Data science", degree=MASTER, current_degree="Bachelor’s in Computer Science",
        degree_stage=FINISHING, graduation=date(2027, 6, 1), countries=["Finland", "Belgium"],
        budget=0, funding=FULL_FUNDING,
    ),
}


def _questions(flow: str, answers: dict) -> tuple[Question, ...]:
    if flow == "jobs":
        return JOBS
    return tuple(q for q in STUDY if q.key != "graduation" or answers.get("degree_stage") != "No degree yet")


def _next_question(questions: tuple[Question, ...], answers: dict) -> Question | None:
    return next((question for question in questions if question.key not in answers), None)


def _question(question: Question, answers: dict, key: str, *, editing: bool) -> None:
    previous = answers.get(question.key)
    with st.form(f"{key}_question_{question.key}_{editing}"):
        if question.kind in {"choice", "custom"}:
            options = question.choices
            if previous and previous not in options:
                options = (*options, previous)
            value = st.selectbox(
                question.label, options, index=options.index(previous) if previous in options else None,
                accept_new_options=question.kind == "custom", help=question.help,
            )
        elif question.kind == "multiple":
            options = tuple(dict.fromkeys((*question.choices, *(previous or ()))))
            value = st.multiselect(
                question.label, options, default=previous or (), max_selections=7,
                accept_new_options=True, help="Choose one or more, type another country, or select No country preference.",
            )
        elif question.kind == "date":
            value = st.date_input(question.label, value=previous, min_value=date(1950, 1, 1),
                                  max_value=date(2100, 12, 31), help=question.help)
        elif question.kind == "budget":
            value = st.number_input(question.label, value=previous, min_value=0, max_value=1000000,
                                    step=500, help=question.help)
        else:
            value = st.text_input(question.label, value=previous or "", max_chars=120, help=question.help)
        submitted = st.form_submit_button("Save answer" if editing else "Continue", type="primary")
    if not submitted:
        return
    if isinstance(value, str):
        value = value.strip()
        if len(value) > 120:
            st.warning("Use 120 characters or fewer.")
            return
    if question.kind != "date" and (value is None or value == "" or value == []):
        st.warning("Enter or choose an answer to continue.")
        return
    if question.kind == "multiple" and (
        any(not item.strip() or len(item) > 80 for item in value) or (ANYWHERE in value and len(value) > 1)
    ):
        st.warning("Choose specific countries or No country preference on its own.")
        return
    if question.key == "deadline":
        earliest = answers.get("earliest")
        if earliest and value and value < earliest:
            st.warning("The latest acceptable start must be on or after your earliest start.")
            return
    if question.key == "earliest" and value and answers.get("deadline") and answers["deadline"] < value:
        answers.pop("deadline")
    if question.key == "degree_stage" and previous != value:
        answers.pop("graduation", None)
    answers[question.key] = value
    st.session_state.pop(f"{key}_edit", None)
    st.rerun()


def _answers_summary(questions: tuple[Question, ...], answers: dict, key: str, state_key: str) -> None:
    with st.expander("Review or edit your answers"):
        for question in questions:
            if question.key not in answers:
                continue
            value = answers[question.key]
            if value is None:
                value = "Flexible / not specified"
            elif isinstance(value, list):
                value = ", ".join(value)
            elif question.kind == "budget":
                value = f"€{value:,}"
            st.text(f"{question.label.rstrip('?')} · {value}")
        options = {question.key: question.label for question in questions if question.key in answers}
        if options:
            selection = st.selectbox("Answer to edit", tuple(options), index=None, format_func=lambda item: options.get(item, item),
                                     key=f"{key}_edit_choice")
            if st.button("Edit selected answer", disabled=selection is None, key=f"{key}_edit_button"):
                st.session_state[f"{key}_edit"] = selection
                st.rerun()
        if st.button("Clear answers for this question", key=f"{key}_clear"):
            answers.clear()
            st.session_state.pop(f"{state_key}_fictional", None)
            for name in ("use_resume", "work"):
                st.session_state.pop(f"{key}_{name}", None)
            st.rerun()


def reset_resume_permission(prefix: str) -> None:
    for flow in ("jobs", "study"):
        st.session_state.pop(f"{prefix}_{flow}_use_resume", None)


def _job_results(answers: dict, resume: str) -> None:
    st.markdown("#### Job search links")
    st.caption("Use these searches to discover roles. Work arrangements and sponsorship depend on the employer’s official posting.")
    if answers["deadline"] and answers["deadline"] < date.today():
        st.warning("Your latest acceptable start date has passed. Update your dates before narrowing the search.")
    for lead in job_searches(**answers, resume_text=resume):
        with st.container(border=True):
            st.markdown(f"**{lead.title}** · {lead.provider}")
            st.write(f"**Fit** · {lead.fit}")
            st.write(f"**Gap to check** · {lead.gap}")
            st.write(f"**Next action** · {lead.next_action}")
            st.link_button(f"Open {lead.provider} search", lead.url)
            st.caption(f"Search destination last checked {lead.checked_on} · [Provider guide]({lead.source_url})")


def _study_results(answers: dict, resume: str, key: str) -> None:
    st.markdown("#### Compare programmes")
    st.caption(f"Curated demo catalog · Official sources checked {CHECKED_ON} · 2027–2029 intake")
    programmes = programme_matches(answers["field"], answers["degree"], tuple(answers["countries"]))
    if not programmes:
        st.info("No verified programme in the demo catalog matches this field, degree, and country choice.")
    if programmes and answers["degree_stage"] == "No degree yet":
        st.info("Both programmes require a relevant undergraduate degree or a recognised equivalent. Check the listed prerequisites.")
    if programmes and (signals := resume_skill_signals(resume, ("Python", "SQL", "Statistics", "Machine Learning"))):
        st.caption(f"Your résumé mentions {', '.join(signals)}. Check academic prerequisites against your transcript.")
    for item in programmes:
        with st.container(border=True):
            st.markdown(f"**{item['title']}** · {item['intake']}")
            st.write(item["study_path"])
            st.write(item["focus"])
            st.write(f"**Entry requirements** · {item['requirements']}")
            st.write(f"**Application documents** · {item['application_documents']}")
            st.write(f"**Document deadlines** · {item['deadlines']}")
            st.write(f"**Fees and funding** · {item['funding']}")
            st.write(budget_note(item, answers["budget"], answers["funding"]))
            for note in programme_timeline(item, answers["degree_stage"], answers.get("graduation"),
                                           answers["funding"], date.today()):
                st.info(note)
            st.write(f"**Eligibility unverified** · {item['verify']}")
            for link in item["links"]:
                st.markdown(f"[{link['label']}]({link['url']})")
    discovery = CATALOG["discovery"]
    st.link_button(discovery["label"], discovery["url"])
    if st.checkbox("Can I work while studying?", key=f"{key}_work"):
        guidance = CATALOG["student_work"]
        chosen = {country.casefold() for country in answers["countries"]}
        available = [
            (country, source) for country, source in guidance.items()
            if country.casefold() in chosen or ANYWHERE.casefold() in chosen
        ]
        st.caption(f"Government guidance checked {CHECKED_ON}. Check the current rules for your route and permit.")
        for country, source in available:
            st.markdown(f"[{source['label']}]({source['url']})")
        missing = chosen - {country.casefold() for country in guidance}
        if missing and ANYWHERE.casefold() not in chosen:
            st.info("For selected countries without a link, look up guidance from the national immigration authority.")
        if ANYWHERE.casefold() in chosen or missing.intersection(country.casefold() for country in EURES_COUNTRIES):
            directory = CATALOG["study_work_directory"]
            st.markdown(f"[{directory['label']}]({directory['url']})")


def render_ask_skillforge(resume_reader: Callable[[], str], *, prefix: str) -> None:
    with st.container(border=True):
        st.subheader("Ask SkillForge")
        st.caption("Choose a question. Your answers are used within this session.")
        st.page_link("pages/12_Occupation_Explorer.py", label="Browse occupations and qualification references")
        left, right = st.columns(2)
        if left.button("What jobs fit me?", key=f"{prefix}_jobs"):
            st.session_state[f"{prefix}_flow"] = "jobs"
        if right.button("Where should I study next?", key=f"{prefix}_study"):
            st.session_state[f"{prefix}_flow"] = "study"
        flow = st.session_state.get(f"{prefix}_flow")
        if flow is None:
            return
        key = f"{prefix}_{flow}"
        state_key = f"ask_guidance_{flow}"
        answers = st.session_state.setdefault(f"{state_key}_answers", {})
        st.markdown("#### Find jobs" if flow == "jobs" else "#### Explore higher education")
        demo_label = "Load fictional remote internship example" if flow == "jobs" else "Load fictional funded master’s example"
        if st.button(demo_label, key=f"{key}_demo"):
            answers.clear()
            answers.update(ANSWERS[flow])
            st.session_state[f"{state_key}_fictional"] = True
            st.session_state.pop(f"{key}_edit", None)
            st.session_state.pop(f"{key}_use_resume", None)
        fictional = st.session_state.get(f"{state_key}_fictional", False)
        if fictional:
            st.caption("Fictional demo answers · uses the preferences shown below.")
        questions = _questions(flow, answers)
        editing = st.session_state.get(f"{key}_edit")
        question = next((item for item in questions if item.key == editing), None)
        question = question or _next_question(questions, answers)
        if question:
            _question(question, answers, key, editing=question.key == editing)
        if answers:
            _answers_summary(questions, answers, key, state_key)
        if question:
            return
        use_resume = not fictional and st.checkbox(
            "Use this résumé locally for this guidance", key=f"{key}_use_resume",
            help="Only skill labels are used here. Job sites receive preset search filters.",
        )
        resume = allowed_resume_text(use_resume, resume_reader)
        if use_resume and not resume.strip():
            st.caption("No résumé is available. Guidance uses your answers.")
        if flow == "jobs":
            _job_results(answers, resume)
        else:
            _study_results(answers, resume, key)
