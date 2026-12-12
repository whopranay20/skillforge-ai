import streamlit as st

from modules.career_dashboard import render_dashboard
from modules.career_forms import APPLICATIONS, DATA, LEARNING, MATCHER, OPPORTUNITIES, PLANNING, PORTFOLIO, PROFILE, UPLOAD

page = st.navigation(
    {
        "": [st.Page(render_dashboard, title="Home", default=True)],
        "Plan": [
            st.Page(PROFILE, title="Career Profile"),
            st.Page("pages/12_Occupation_Explorer.py", title="Occupation Explorer"),
            st.Page(PLANNING, title="Career Planning"),
        ],
        "Apply": [
            st.Page(OPPORTUNITIES, title="Opportunities"),
            st.Page(APPLICATIONS, title="Application Workspace"),
            st.Page(UPLOAD, title="Resume Upload"),
            st.Page(MATCHER, title="Job Matcher"),
        ],
        "Build": [
            st.Page(LEARNING, title="Learning Hub"),
            st.Page(PORTFOLIO, title="Portfolio & Journal"),
            st.Page("pages/2_Skills_Analyzer.py", title="Skills Analyzer"),
            st.Page("pages/3_Career_Roadmap.py", title="Career Roadmap"),
        ],
        "Manage": [st.Page(DATA, title="Your Data")],
    }
)
page.run()
