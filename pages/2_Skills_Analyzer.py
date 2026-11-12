import streamlit as st

from modules.skill_analysis import CAREER_SKILLS, SKILL_CATALOG, analyze_resume, coverage_percent

st.set_page_config(
    page_title="Skills Analyzer | SkillForge AI",
    page_icon="🔎",
    layout="wide",
)

st.title("🔎 Resume Skills Analyzer")
st.write(
    "Analyze your reviewed resume to identify technical skills, "
    "strengths, and areas to improve."
)

# Resume text comes from the reviewed text on the Resume Upload page.
resume_text = st.session_state.get("resume_text", "")

if not resume_text.strip():
    st.info(
        "Upload a resume on the Resume Upload page first. "
        "Then return here to analyze it."
    )
    st.stop()

career = st.selectbox(
    "Choose your target career",
    list(CAREER_SKILLS.keys()),
)

# The analysis is cheap, so it is recomputed on every run. This means edits made
# on the Resume Upload page can never leave stale results on screen.
analysis = analyze_resume(resume_text, career)
total = len(analysis.results)

# Uncertain skills the user has chosen to count (the widget is drawn further
# down; its value from the previous run is available here via its key).
confirm_key = f"confirm_{career}"
uncertain_names = [r.skill for r in analysis.uncertain]
user_confirmed = [s for s in st.session_state.get(confirm_key, []) if s in uncertain_names]
still_uncertain = [r for r in analysis.uncertain if r.skill not in user_confirmed]

counted = len(analysis.confirmed) + len(user_confirmed)
missing = analysis.missing
score = coverage_percent(counted, total)


def show_evidence(result) -> None:
    """Show where in the resume a skill was found (plain text, no markdown)."""
    for item in result.evidence:
        where = f"  [in {item.section}]" if item.section else ""
        st.text(f"\u201c{item.snippet}\u201d{where}")


st.divider()
st.subheader("Your Results")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Skills detected", counted)
col2.metric("Needs your review", len(still_uncertain))
col3.metric("Not found", len(missing))
col4.metric("Skill coverage", f"{score}%")

st.progress(score / 100 if total else 0)

left, right = st.columns(2)

with left:
    st.subheader("✅ Skills found")
    if analysis.confirmed or user_confirmed:
        for result in analysis.confirmed:
            with st.expander(f"{result.skill} \u2013 see where it was found"):
                show_evidence(result)
        for name in user_confirmed:
            st.write(f"• {name} (confirmed by you)")
    else:
        st.write("No target skills detected yet.")

with right:
    st.subheader("📚 Skills to develop")
    if missing:
        for result in missing:
            st.write(f"• {result.skill}")
    else:
        st.write("No target skills are missing.")

if analysis.uncertain:
    st.divider()
    st.subheader("⚠️ Needs your review")
    st.write(
        "These skills were mentioned, but not in a way that clearly shows you have "
        "them. Read each note, then tick the ones you genuinely have. Only skills "
        "you confirm are counted."
    )
    for result in analysis.uncertain:
        st.write(f"**{result.skill}**: {result.reason}")
        show_evidence(result)
    st.multiselect(
        "Count these as skills I have",
        options=uncertain_names,
        key=confirm_key,
        help="Only tick skills you can honestly demonstrate, for example in an interview.",
    )

with st.expander("Full breakdown (table)"):
    labels = {
        "confirmed": "Detected",
        "uncertain": "Needs review",
        "missing": "Not found",
    }
    rows = []
    for result in analysis.results:
        status = "Confirmed by you" if result.skill in user_confirmed else labels[result.status]
        detail = result.evidence[0].snippet if result.evidence else result.reason
        rows.append({"Skill": result.skill, "Status": status, "Evidence / note": detail})
    st.dataframe(rows, use_container_width=True, hide_index=True)

with st.expander("How is this calculated?"):
    st.markdown(
        "**Skill coverage = skills counted ÷ target skills for the career × 100**, "
        "rounded to the nearest whole number.\n\n"
        "- A skill is **detected** when its name or a listed alias (for example, "
        "\"JS\" for JavaScript) appears as a whole word, with no sign that it is "
        "negated (\"no experience with…\") or only a goal (\"want to learn…\").\n"
        "- A skill goes to **Needs your review** when it appears only in those "
        "contexts, or when only a related term appears (for example, GitHub for Git). "
        "These count only if you confirm them.\n"
        "- Otherwise it is **Not found**."
    )
    st.write("Wording the analyzer looks for, for the career you selected:")
    for skill in CAREER_SKILLS[career]:
        definition = SKILL_CATALOG[skill]
        related = f"; related only: {', '.join(definition.related)}" if definition.related else ""
        st.write(f"• **{skill}**: {', '.join(definition.aliases)}{related}")

st.caption(
    "This is a keyword-based analysis with simple context rules, not an AI judgment. "
    "A skill may be present but missed if your resume uses different "
    "wording, and the context rules can occasionally misread a sentence. "
    "Skill coverage is an estimate of overlap with this skill list, not a hiring probability."
)

if missing:
    st.subheader("Suggested next steps")
    for result in missing[:3]:
        st.write(
            f"• Learn {result.skill} and build a small project that "
            "demonstrates it."
        )