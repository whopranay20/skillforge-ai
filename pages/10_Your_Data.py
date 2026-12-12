import json

import streamlit as st

from modules.career_forms import LEARNING, UPLOAD, workspace_page
from modules.career_store import csv_report
from modules.resume_session import MATCH_JOB_INPUT
from modules.resume_upload_ui import remove_reviewed_resume

REPORTS = {
    "Entire career workspace": None,
    "Profile and skills inventory": {"experience", "skill", "preferences"},
    "Goals and learning milestones": {"goal", "task"},
    "Portfolio": {"project"},
    "Application tracker": {"opportunity"},
    "Drafts and interview practice": {"material", "interview"},
    "Career journal": {"journal"},
    "Saved and custom occupations": {"occupation", "custom_occupation"},
}


def render(store):
    report = st.selectbox("Report to export", tuple(REPORTS))
    records = [row for row in store.records() if REPORTS[report] is None or row["kind"] in REPORTS[report]]
    if records:
        formats = ("JSON", "CSV") if report != "Portfolio" else ("Markdown", "JSON", "CSV")
        option = st.radio("Export format", formats, horizontal=True)
        if option == "CSV":
            export = csv_report(records)
            extension, mime, language = "csv", "text/csv", None
        elif option == "Markdown":
            parts = ["# Portfolio"]
            for row in records:
                parts.extend((f"\n## {row['title']}", f"\n**Goal**\n\n{row.get('goal', '')}",
                              f"\n**Process**\n\n{row.get('process', '')}", f"\n**Outcome**\n\n{row.get('outcome', '')}",
                              f"\n**Skills and tools**\n\n{row.get('skills', '')} {row.get('tools', '')}"))
            export = "\n".join(parts) + "\n"
            extension, mime, language = "md", "text/markdown", "markdown"
        else:
            export = json.dumps(records, ensure_ascii=False, indent=2)
            extension, mime, language = "json", "application/json", "json"
        with st.expander(f"Preview {len(records)} records", expanded=True):
            st.code(export, language=language)
        st.download_button("Download report", export, file_name=f"skillforge-report.{extension}", mime=mime, on_click="ignore")
    else:
        st.info("This report will be available after you save records in the workspace.")
    st.divider()
    st.subheader("Storage and clearing data")
    if store.path is None:
        st.write("Career records are stored in memory for this browser session. Download a report to keep a copy.")
    else:
        st.text(str(store.path))
        st.write("Career records are stored in this SQLite file. Individual records can be deleted on their editing pages.")
    st.write("Learning Hub uses separate browser storage for lessons and notes. Use Learning Hub’s data controls to export or clear it.")
    st.page_link(LEARNING, label="Open Learning Hub data controls", query_params={"view": "data"})
    st.page_link(UPLOAD, label="Review or remove an in-session resume")
    with st.expander("Clear the career workspace"):
        st.write("This clears career records and the reviewed resume in this tab. Exports you’ve already downloaded and separate browser learning data are managed separately.")
        confirmation = st.text_input("Type RESET to confirm", key="career_reset")
        if st.button("Clear career records", disabled=confirmation != "RESET"):
            store.reset()
            remove_reviewed_resume()
            st.session_state.pop(MATCH_JOB_INPUT, None)
            for key in ("occupation_recent", "occupation_search", "occupation_query_context", "occupation_comparison_keys"):
                st.session_state.pop(key, None)
            st.session_state["career_notice"] = "Career records cleared."
            st.rerun()


workspace_page("Your Data", "Preview exports and manage what is stored locally.", render)
