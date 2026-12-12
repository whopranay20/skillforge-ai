from pathlib import Path

import streamlit as st

from modules.career_evidence import DEMONSTRATED, PREFERRED, REQUIRED, TRANSFERABLE, UNSPECIFIED, analyze_role, posting_details
from modules.career_forms import (
    APPLICATIONS, Field, PLANNING, STAGES, editor, show_lines, workspace_page
)
from modules.resume_session import get_resume_text

FIELDS = {
    "title": Field("Role title", required=True),
    "company": Field("Company"),
    "source": Field("Source or posting address"),
    "stage": Field("Application stage", choices=STAGES),
    "applied": Field("Date applied", "date"),
    "follow_up": Field("Follow-up date", "date"),
    "contact": Field("Contact details you want to keep"),
    "notes": Field("Notes", "long"),
    "description": Field("Job description", "long"),
}


def _demo():
    st.session_state["role_description"] = (Path(__file__).resolve().parents[1] / "sample_data/job_description.txt").read_text(
        encoding="utf-8"
    )
    st.session_state["role_demo"] = True
    st.session_state["role_requested"] = True


def analysis_view(text, records):
    result = analyze_role(text, records, get_resume_text())
    sections = posting_details(text)
    st.subheader("What the role appears to involve")
    show_lines(result.responsibilities[:5], "The posting has no clearly labeled responsibilities. Read the original description for context.")
    with st.expander("Requirements and experience as written"):
        for label in (REQUIRED, PREFERRED, UNSPECIFIED):
            st.markdown(f"**{label}**")
            show_lines(sections.get(label, ()), "No statements were clearly labeled with this priority.")
        st.markdown("**Experience expectations**")
        show_lines(result.expectations, "No explicit experience statements found.")
    st.subheader("Compare with your evidence")
    if result.requirements:
        required = [item for item in result.requirements if item.priority == REQUIRED]
        shown = sum(item.status == DEMONSTRATED for item in required)
        nearby = sum(item.status == TRANSFERABLE for item in required)
        st.write(
            f"Your examples demonstrate {shown} of {len(required)} recognized required skills. "
            f"{nearby} more have potentially transferable evidence."
            if required else "The posting leaves priority unclear for some skills. Ask which ones matter first."
        )
        st.caption("A gap means the supplied evidence does not show the skill. Use the comparison to decide what to clarify or practice.")
        st.dataframe([{"Skill": item.skill, "Priority": item.priority, "Assessment": item.status,
                       "Profile or resume evidence": item.evidence, "Posting wording": item.wording}
                      for item in result.requirements], hide_index=True, width="stretch")
        for item in result.requirements:
            if item.status == DEMONSTRATED:
                st.text(f"Tailoring idea · Bring your {item.skill} example forward. {item.evidence}")
                break
    else:
        st.info("No known skills were detected. Use the requirement wording above or add relevant skills to your profile.")
    st.subheader("Questions for the employer")
    for question in result.questions:
        st.write(question)
    st.caption("This is a rule-based reading of the supplied text. Hiring decisions include factors outside this comparison.")


def render(store):
    records = store.records()
    saved = [row for row in records if row["kind"] == "opportunity"]
    compare, tracker = st.tabs(["Analyze a posting", "Application tracker"])
    with compare:
        st.button("Load labeled demo posting", on_click=_demo)
        description = st.text_area("Paste a job description", key="role_description", height=220, max_chars=12000,
                                   on_change=lambda: st.session_state.update(role_demo=False, role_requested=False))
        if st.session_state.get("role_demo"):
            st.caption("Demo posting · Junior Data Analyst")
        if st.button("Analyze posting", type="primary"):
            st.session_state["role_requested"] = True
        if st.session_state.get("role_requested"):
            if description.strip():
                analysis_view(description, records)
                st.caption("Save this posting in Application tracker to build a plan or practice an interview from it.")
            else:
                st.warning("Paste a job description to analyze it.")
    with tracker:
        query = st.text_input("Search saved opportunities").strip().casefold()
        stage = st.selectbox("Filter by stage", ("All stages", *STAGES))
        matches = [row for row in saved if query in f"{row['title']} {row.get('company', '')} {row.get('notes', '')}".casefold()
                   and (stage == "All stages" or row.get("stage") == stage)]
        if matches:
            st.dataframe([{"Role": row["title"], "Company": row.get("company"), "Stage": row.get("stage"),
                           "Applied": row.get("applied"), "Follow-up": row.get("follow_up")} for row in matches],
                         hide_index=True, width="stretch")
        else:
            st.info("No opportunities match these filters." if saved else "Save a posting or add an opportunity you heard about.")
        defaults = {"description": description}
        if st.session_state.get("role_demo"):
            defaults.update(title="Junior Data Analyst (demo)", company="Example company")
        posting = editor(store, "opportunity", "Opportunity", FIELDS, matches, key="opps_editor", defaults=defaults)
        if posting:
            with st.container(horizontal=True):
                st.page_link(PLANNING, label="Set a goal for this role", query_params={"target": posting["title"]})
                st.page_link(APPLICATIONS, label="Draft or practice for this role", query_params={"role": posting["id"]})


workspace_page("Opportunities", "Read a posting against your own evidence and track opportunities you choose to pursue.", render)
