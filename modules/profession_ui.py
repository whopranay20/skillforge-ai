"""Shared Streamlit components for local occupation and learning guidance."""

import streamlit as st

from modules.learning_resources import COUNTRIES, LANGUAGES, NO_COURSE, licensing_check, practice_for, resources_for
from modules.occupation_catalog import ESCO, OCCUPATIONS, Occupation, demo_text
from modules.job_matcher import occupation_evidence


def learning_preferences(prefix: str) -> tuple[str | None, str]:
    jurisdiction, locale = st.columns(2)
    country = jurisdiction.selectbox(
        "Country of practice", COUNTRIES, index=None, accept_new_options=True,
        placeholder="Choose or type a country", key=f"{prefix}_country",
        help="Used for licensing signposts. Check state or regional rules where applicable.",
    )
    language = locale.selectbox(
        "Learning language", LANGUAGES, accept_new_options=True, key=f"{prefix}_language",
        help="Filters the local learning catalog. Posting and résumé text are compared as entered.",
    )
    return country, language or LANGUAGES[0]


def render_licensing(posting: str, country: str | None) -> bool:
    check = licensing_check(posting, country)
    if check is None:
        return False
    st.warning(
        "Licensing or registration may apply. Check the requirements for your country and region "
        "before practising. These learning resources and exercises do not confer permission to practise."
    )
    if check.url:
        st.link_button(check.regulator, check.url)
        st.caption(f"Official regulator · Last checked {check.checked_on}")
    elif country:
        st.caption("No verified regulator link for this role and country. Check with your local authority.")
    else:
        st.caption("Select your country of practice to look for a verified regulator link.")
    return True


def render_esco_source(occupation: Occupation | None = None) -> None:
    with st.expander(f"Occupation data · ESCO {ESCO.release} · {ESCO.locale}"):
        st.caption(ESCO.attribution)
        st.caption("SkillForge selected the relationships shown here and added its own display labels and matching aliases.")
        st.markdown(f"[ESCO documentation]({ESCO.source_url}) · [Reuse terms]({ESCO.reuse_url})")
        if occupation:
            st.markdown(f"[Official ESCO occupation record]({ESCO.source_record(occupation.uri)})")
            st.text(f"{occupation.label} · {occupation.uri}")


def render_learning_steps(
    gaps: tuple[str, ...], language: str, *, licensing_flag: bool = False,
) -> None:
    st.subheader("Priority learning steps")
    if not gaps:
        st.caption("No priority gaps to plan for in this comparison.")
        return
    st.caption(
        "Use a resource to get started, then make a work sample you can explain. "
        "Access notes describe the linked materials as checked on the dates shown."
    )
    for index, skill in enumerate(gaps):
        with st.expander(skill, expanded=index == 0):
            resources = resources_for(skill, language)
            if not resources:
                st.write(NO_COURSE)
                st.caption("The local catalog has no checked resource for this skill in the selected language.")
            for resource in resources:
                st.markdown(f"**{resource.kind}** · [{resource.title}]({resource.url})")
                st.caption(
                    f"{resource.provider} · {resource.language} · {resource.level} · "
                    f"Last checked {resource.checked_on}"
                )
                st.write(resource.access)
            st.markdown("**Practical exercise**")
            exercise = practice_for(skill)
            if licensing_flag:
                st.write(
                    "Prepare a fictional scenario and a one-page learning reflection for feedback from a "
                    "qualified supervisor. Use the exercise to discuss what to practise under supervision."
                )
            elif exercise:
                st.write(exercise.title)
                st.write(exercise.deliverable)
            else:
                st.write(
                    "Choose a fictional or public example. Make one small work sample that demonstrates "
                    "the skill, and add a short note explaining your process, result, and one limitation."
                )


def render_occupation_roadmap(resume: str, initial: str | None, *, demo: bool) -> None:
    choices = list(OCCUPATIONS)
    name = st.selectbox(
        "ESCO occupation", choices, index=choices.index(initial) if initial in OCCUPATIONS else 0,
        key="esco_roadmap_occupation",
    )
    occupation = OCCUPATIONS[name]
    if demo:
        resume, _ = demo_text(name)
        st.caption("Fictional résumé for this occupation.")
    elif not resume.strip():
        st.info("Upload a résumé to see your evidence alongside the occupation reference.")
    country, language = learning_preferences("esco_roadmap")
    render_esco_source(occupation)
    flag = render_licensing(occupation.label, country)
    snippets = occupation_evidence(resume, occupation)
    st.subheader("Occupation skills and résumé evidence")
    st.caption("Essential and optional describe the ESCO reference. Check the matcher for a specific employer's requirements.")
    st.dataframe(
        [
            {
                "Skill": skill.name,
                "ESCO label": skill.label,
                "ESCO relationship": skill.relationship.title(),
                "ESCO skill ID": skill.uri,
                "Résumé evidence": snippets.get(skill.name, "Not evidenced in this résumé" if resume.strip() else "No résumé supplied"),
            }
            for skill in occupation.skills
        ],
        hide_index=True,
        width="stretch",
    )
    gaps = tuple(skill.name for skill in occupation.skills if skill.relationship == "essential" and skill.name not in snippets)
    render_learning_steps(gaps, language, licensing_flag=flag)
