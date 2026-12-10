import streamlit as st

from modules.career_forms import Field, PLANNING, TITLE, UPLOAD, editor, render_fields, workspace_page
from modules.resume_session import get_resume_text

EXPERIENCE_FIELDS = {
    "title": TITLE,
    "category": Field("Type of experience", choices=(
        "Work", "Education", "Project", "Volunteering", "Certification", "Transferable experience"
    )),
    "organization": Field("Organization or setting (optional)"),
    "period": Field("Dates as you want them shown (optional)"),
    "details": Field("What you did", "long", required=True),
    "accomplishment": Field("Accomplishment or evidence (optional)", "long"),
}
SKILL_FIELDS = {
    "title": Field("Skill name", required=True),
    "proficiency": Field("Proficiency (optional)", choices=("Unspecified", "Learning", "Working knowledge", "Advanced")),
    "evidence": Field("Example of how you used this skill (optional)", "long"),
}
PREFERENCE_FIELDS = {
    "interests": Field("Interests", "long"),
    "conditions": Field("Preferred working conditions", "long"),
    "constraints": Field("Constraints or considerations", "long"),
    "priorities": Field("Career priorities", "long"),
}


def render(store):
    experiences = store.records("experience")
    inventory = store.records("skill")
    st.caption("Your entries are the source for evidence and drafts throughout the career workspace.")
    experience_tab, skill_tab, preference_tab = st.tabs(["Experience", "Skills inventory", "Preferences"])
    with experience_tab:
        resume = get_resume_text()
        defaults = {}
        if resume and st.checkbox("Use reviewed resume text in a new experience entry"):
            defaults["details"] = resume[:6000]
            st.caption("Select and edit the relevant passage before saving. The first 6,000 characters are available.")
        elif not resume:
            st.page_link(UPLOAD, label="Review an optional resume upload")
        if not experiences:
            st.info("Start with anything you’ve done, such as paid work, study, caregiving, or a community project.")
        editor(store, "experience", "Experience", EXPERIENCE_FIELDS, experiences, key="profile_experience", defaults=defaults)
    with skill_tab:
        if not inventory:
            st.info("Add skills you want to carry forward. A concrete example helps the matcher assess how you used each one.")
        editor(store, "skill", "Skill", SKILL_FIELDS, inventory, key="profile_skill")
    with preference_tab:
        preference = next(iter(store.records("preferences")), {})
        with st.form("profile_preferences"):
            values = render_fields(PREFERENCE_FIELDS, preference)
            if st.form_submit_button("Save preferences", type="primary"):
                store.save("preferences", {"title": "Career preferences", **values}, "preferences")
                st.success("Preferences saved.")
    st.page_link(PLANNING, label="Explore careers or set a goal")


workspace_page("Career Profile", "Collect experience, skills, and preferences you can reuse in your career plans.", render)
