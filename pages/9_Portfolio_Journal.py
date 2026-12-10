import streamlit as st

from modules.career_forms import DATA, Field, TITLE, editor, workspace_page


PROJECT_FIELDS = {
    "title": TITLE,
    "context": Field("Where this work happened", choices=("Personal", "Study", "Employment", "Volunteering", "Learning plan", "Other")),
    "goal": Field("What you set out to do", "long", required=True),
    "process": Field("Your process and contribution", "long", required=True),
    "tools": Field("Tools or materials used"),
    "outcome": Field("Outcome or current evidence", "long"),
    "skills": Field("Skills demonstrated"),
    "role": Field("Target role or goal (optional)"),
}
JOURNAL_FIELDS = {
    "title": TITLE,
    "category": Field("Entry type", choices=("Accomplishment", "Lesson learned", "Interview reflection", "Career decision")),
    "date": Field("Date", "date"),
    "reflection": Field("What happened and what would you carry forward?", "long", required=True),
}


def render(store):
    work, journal = st.tabs(["Portfolio", "Career journal"])
    with work:
        st.write("Document your contribution, the choices you made, and the result you can show. In-progress work is welcome.")
        projects = store.records("project")
        if projects:
            st.dataframe([{"Project": row["title"], "Context": row.get("context"), "Skills": row.get("skills"),
                           "Target role": row.get("role")} for row in projects], hide_index=True, width="stretch")
        else:
            st.info("Start with a project from work, study, volunteering, or personal practice.")
        editor(store, "project", "Project", PROJECT_FIELDS, projects, key="portfolio_projects")
    with journal:
        entries = store.records("journal")
        if entries:
            st.dataframe([{"Entry": row["title"], "Type": row.get("category"), "Date": row.get("date"),
                           "Reflection": row.get("reflection")} for row in entries], hide_index=True, width="stretch")
        else:
            st.info("Add a brief reflection on something you learned or a choice you made.")
        editor(store, "journal", "Journal entry", JOURNAL_FIELDS, entries, key="portfolio_journal")
    st.page_link(DATA, label="Preview and export portfolio or journal")


workspace_page("Portfolio & Journal", "Keep work samples, accomplishments, and decisions in one place.", render)
