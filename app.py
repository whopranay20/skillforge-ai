
import streamlit as st

st.set_page_config(
    page_title="SkillForge AI",
    page_icon="S",
    layout="wide",
)

st.title("SkillForge AI")
st.subheader("Your Personal Career Intelligence Platform")

st.write(
    "Discover your skill gaps, compare your resume "
    "with job requirements, and build a learning roadmap."
)

st.info("Welcome! Your career analysis workspace is ready.")

st.markdown("### Explore the platform")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("#### Resume Analysis")
    st.write("Upload a resume and extract its text.")

with col2:
    st.markdown("#### Skill Matching")
    st.write("Compare your skills with a job description.")

with col3:
    st.markdown("#### Learning Roadmap")
    st.write("Identify skills to develop next.")

st.caption("SkillForge AI | Portfolio Project")
