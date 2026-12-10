import streamlit as st

from modules.career_evidence import analyze_role, answer_feedback, change_preview, draft_from_evidence, interview_questions
from modules.career_forms import Field, MATCHER, PROFILE, TITLE, UPLOAD, choose_record, editor, workspace_page
from modules.resume_session import get_resume_text

MATERIAL_FIELDS = {
    "title": TITLE,
    "type": Field("Material", choices=("Resume section", "Professional summary", "Cover letter")),
    "original": Field("Original text", "long"),
    "draft": Field("Editable draft", "long", required=True),
}
INTERVIEW_FIELDS = {
    "title": TITLE,
    "role": Field("Role"),
    "question": Field("Question", "long"),
    "answer": Field("Text answer", "long", required=True),
    "reflection": Field("Reflection", "long"),
}


def materials(store, records, posting):
    st.caption("Automated suggestions are advisory. Review every draft for accuracy before you share it.")
    resume = st.text_area("Resume text to review", value=get_resume_text()[:12000], max_chars=12000, height=190)
    st.page_link(UPLOAD, label="Upload and review a resume")
    st.page_link(MATCHER, label="Open the original job match demo")
    if st.button("Check resume structure"):
        if not resume.strip():
            st.warning("Paste resume text or review an upload first.")
        else:
            lines = [line.strip() for line in resume.splitlines() if line.strip()]
            action_lines = sum(any(word in line.casefold().split() for word in (
                "built", "managed", "created", "organized", "wrote", "supported", "designed", "used",
            )) for line in lines)
            st.write(f"Found {len(lines)} nonblank lines and {action_lines} lines with common action words.")
            if action_lines:
                st.success("Your draft includes actions a reader can follow.")
            else:
                st.info("Add a concrete action to experience descriptions where you can support it.")
            if any(len(line.split()) > 34 for line in lines):
                st.info("Consider splitting long descriptions into an action and an outcome.")
            if not any(line.casefold().rstrip(":") in {"experience", "projects", "education", "volunteering"}
                       for line in lines):
                st.info("Consider a heading such as Experience, Projects, or Volunteering to help readers scan.")
            st.write("Where a description is broad, add who or what you supported and what happened. Use figures you can explain.")

    evidence = choose_record([row for row in records if row["kind"] == "experience"],
                             "Profile experience for a draft", key="material_source", empty="Use the text you provide below")
    original = evidence.get("details", "") if evidence else resume
    if evidence and evidence.get("accomplishment"):
        original += "\n" + evidence["accomplishment"]
    kind = st.radio("Drafting help", MATERIAL_FIELDS["type"].choices, horizontal=True)
    target = posting["title"] if posting else ""
    defaults = {"title": f"{kind} for {target}" if target else kind, "type": kind, "original": original[:6000],
                "draft": draft_from_evidence(kind, original, target)[:6000]}
    if not original.strip():
        st.caption("Add experience in Career Profile or write your own source text first.")
        st.page_link(PROFILE, label="Add a source example")
    else:
        st.caption("The suggested draft uses your source wording. Edit it to suit your voice.")
    draft = editor(store, "material", "Draft", MATERIAL_FIELDS,
                   [row for row in records if row["kind"] == "material"],
                   key=f"application_drafts_{kind}", defaults=defaults)
    preview = draft or defaults
    if preview["draft"]:
        with st.expander("Preview changes"):
            st.code(change_preview(preview["original"], preview["draft"]) or "The original and draft text match.", language="diff")
        st.download_button("Download this draft", preview["draft"], file_name="skillforge-draft.txt",
                           mime="text/plain", on_click="ignore")


def interview(store, records, posting):
    analysis = analyze_role(posting.get("description", "") if posting else "", records, get_resume_text())
    category = st.selectbox("Question category", ("Experience", "Skills", "Scenarios", "Motivation"))
    question = interview_questions(analysis)[category]
    st.text(question)
    with st.expander("Find an example in your profile"):
        matching = [item for item in analysis.requirements if item.status in {"Demonstrated match", "Possible transferable match"}]
        for item in matching[:3]:
            st.text(f"{item.skill} · {item.evidence}")
        if not matching:
            for example in [row for row in records if row["kind"] in {"experience", "project"}][:3]:
                st.text(example["title"])
            st.caption("Choose a real example and describe the context, your action, and what happened.")
    st.caption("Use context, action, and outcome if the structure helps. Practice telling the story in your own words.")
    answer = st.text_area("Your practice answer", height=160, max_chars=6000,
                          key=f"interview_input_{posting['id'] if posting else 'general'}_{category}")
    review, save = st.columns(2)
    if review.button("Review answer", type="primary"):
        for suggestion in answer_feedback(answer, category, question):
            st.write(suggestion)
        st.caption("This local checklist focuses on relevance, clarity, and specificity.")
    if save.button("Save practice answer", disabled=not answer.strip()):
        title = f"{category} practice"
        store.save("interview", {"title": title, "role": posting["title"] if posting else "",
                                 "question": question, "answer": answer.strip(), "reflection": ""})
        st.session_state["career_notice"] = "Practice answer saved."
        st.rerun()
    with st.expander("Questions to ask the interviewer"):
        for item in analysis.questions:
            st.write(item)
    editor(store, "interview", "Practice entry", INTERVIEW_FIELDS,
           [row for row in records if row["kind"] == "interview"], key="application_practice")


def render(store):
    records = store.records()
    opportunities = [row for row in records if row["kind"] == "opportunity"]
    if role_id := st.query_params.get("role"):
        if any(row["id"] == role_id for row in opportunities):
            st.session_state["applications_posting"] = role_id
        st.query_params.clear()
    posting = choose_record(opportunities, "Optional saved role", key="applications_posting", empty="General preparation")
    draft_tab, interview_tab = st.tabs(["Materials", "Interview practice"])
    with draft_tab:
        materials(store, records, posting)
    with interview_tab:
        interview(store, records, posting)


workspace_page("Application Workspace", "Review, draft, and practice using examples you can stand behind.", render)
