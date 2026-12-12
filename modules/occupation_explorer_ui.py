"""Public occupation discovery and separate, local saved choices."""

from __future__ import annotations

import streamlit as st

from modules.career_evidence import analyze_role
from modules.career_forms import Field, LEARNING, MATCHER, PLANNING, editor
from modules.job_matcher import MATCHER_CATALOG
from modules.occupation_directory import CatalogError, OccupationDirectory, normalize
from modules.resume_session import get_resume_text
from modules.skill_analysis import analyze_skills

PAGE = "pages/12_Occupation_Explorer.py"
PAGE_SIZE = 12
COMPARE_KEY = "occupation_comparison_keys"


def _save_control(store, profile: dict, saved: dict) -> None:
    key = profile["key"]
    if record := saved.get(key):
        if st.button("Remove saved occupation", key=f"occupation_unsave_{key}"):
            store.delete("occupation", record["id"])
            st.rerun()
    elif st.button("Save occupation", key=f"occupation_save_{key}"):
        store.save("occupation", {"title": profile["title"], "catalog_key": key})
        st.rerun()


def _compare_control(key: str) -> None:
    compare = st.session_state.setdefault(COMPARE_KEY, [])
    if key in compare:
        if st.button("Remove from comparison", key=f"occupation_uncompare_{key}"):
            compare.remove(key)
            st.rerun()
    elif st.button("Add to comparison", key=f"occupation_compare_{key}", disabled=len(compare) >= 3):
        compare.append(key)
        st.rerun()
    if len(compare) >= 3:
        st.caption("Compare opens up to three selected profiles.")


def _text_items(items) -> None:
    for item in items:
        st.text(item)


def profile_actions(profile: dict) -> None:
    st.page_link(
        PLANNING, label="Plan for this occupation",
        query_params={"target": profile["title"][:160], "occupation": profile["key"]},
    )
    st.page_link(MATCHER, label="Compare with a specific job posting")


def _competencies(profile: dict) -> None:
    competencies = profile.get("competencies", ())
    if not competencies:
        st.caption("This record does not include competency ratings. Use its duties and a specific posting to guide a gap review.")
        return
    st.caption(
        "These are source competency labels. Importance ratings describe the occupation on a 1–5 scale. "
        "Employer requirements come from the actual posting."
    )
    labels = [item.get("local_name", item["label"]) for item in competencies]
    use_resume = st.checkbox("Use my reviewed résumé for this skill comparison", key=f"catalog_resume_{profile['key']}")
    resume = get_resume_text() if use_resume else ""
    evidence = {}
    if resume:
        analysis = analyze_skills(resume, labels, catalog=MATCHER_CATALOG, exclude_training_only=True)
        evidence = {item.skill: item.evidence[0].snippet for item in analysis.confirmed}
    for index, skill in enumerate(competencies):
        if index == 8:
            break
        name = skill.get("local_name", skill["label"])
        row = f"{skill['label']} · {skill['relationship']}"
        if importance := skill.get("importance"):
            row += f" · {importance:.2f}/5"
        st.text(row)
        if resume:
            st.text(evidence.get(name, "No clear résumé mention. Check other evidence before deciding whether to study this."))
    if len(competencies) > 8:
        with st.expander("More source competencies"):
            st.dataframe([
                {"Competency": item["label"], "Source category": item["relationship"],
                 "Source ID": item["source_id"], "Source importance": item.get("importance"),
                 "Source data date": item.get("observation_date")}
                for item in competencies[8:]
            ], hide_index=True, width="stretch")
    if labels:
        target = next((name for name in labels if name not in evidence), labels[0])
        st.page_link(LEARNING, label="Open a practice path for this skill", query_params={"skill": target[:70]})


def _profile(store, profile: dict, saved: dict) -> None:
    st.subheader(profile["title"])
    key = profile["key"]
    st.caption(f"{profile['source_name']} · {profile['release']} · {profile['region']} · {profile['locale']}")
    st.text(f"Official identifier · {profile['code']}")
    if path := profile.get("classification_path"):
        st.caption(" → ".join(path))
    if profile["description"]:
        st.text(profile["description"])
    else:
        st.caption("The local extract has no description for this record.")
    top, secondary = st.columns(2)
    with top:
        _save_control(store, profile, saved)
    with secondary:
        _compare_control(key)
    profile_actions(profile)
    overview, skill, source = st.tabs(["Duties and entry", "Skills and practice", "Sources and relationships"])
    with overview:
        for heading, field in (("Work activities", "activities"), ("Published employment requirements", "qualifications"),
                               ("Skill attributes", "skill_attributes"), ("Specialisations", "specialisations")):
            if values := profile.get(field):
                with st.expander(heading, expanded=field in {"activities", "qualifications"}):
                    _text_items(values)
        if licensing := profile.get("licensing"):
            st.warning("The classification mentions registration or licensing. Check the current requirements for your jurisdiction.")
            st.text(licensing)
        else:
            st.caption("This profile does not establish licensing or permission to practise.")
        if aliases := profile["aliases"]:
            with st.expander(f"Alternative job titles ({len(aliases)})"):
                _text_items(aliases)
    with skill:
        _competencies(profile)
    with source:
        st.link_button("Open official occupation source", profile["official_url"])
        st.caption(profile["credit"])
        st.markdown(f"[Dataset release]({profile['source_url']}) · [{profile['license']}]({profile['license_url']})")
        st.caption(f"Source checked {profile['checked_on']}")
        if crosswalks := profile["crosswalks"]:
            st.write("Published classification correspondences")
            st.dataframe([
                {"Target classification": item["target_system"], "Code": item["target_code"],
                 "Title": item["target_title"], "Relationship": item["relationship"]}
                for item in crosswalks
            ], hide_index=True, width="stretch")
            st.caption("These mappings preserve source scope and do not establish equivalence of qualifications.")
        if related := profile["related"]:
            st.write("Occupations listed as related by the source")
            for item in related:
                st.page_link(PAGE, label=item["title"], query_params={"profile": item["key"]})


def _public_browse(store, directory: OccupationDirectory, saved: dict) -> None:
    stats = directory.stats()
    st.caption(
        f"{stats['profiles']:,} source profiles · {stats['distinct_aliases']:,} distinct alternative titles · "
        f"{stats['groups']} named source groups"
    )
    with st.expander("Datasets and reuse"):
        for row in stats["sources"]:
            suffix = " · curated fixture" if row["code"] == "esco" else ""
            st.write(f"**{row['name']}** · {row['release']} · {row['profiles']:,} profiles{suffix}")
            st.caption(row["credit"])
            st.markdown(f"[Official release]({row['source_url']}) · [Reuse terms]({row['license_url']})")
    sources = {row["code"]: row["region"] for row in stats["sources"]}
    query = st.text_input("Search title, alternative title, or classification code", key="occupation_search", max_chars=120)
    left, right = st.columns(2)
    source = left.selectbox("Source region", [None, *sources], format_func=lambda key: sources.get(key, "All regions"))
    groups = tuple(group for group in directory.groups(source) if group)
    group = right.selectbox("Occupation group", [None, *groups], format_func=lambda item: item or "All groups")
    search_state = (query, source, group)
    if st.session_state.get("occupation_query_context") != search_state:
        st.session_state["occupation_query_context"] = search_state
        st.session_state["occupation_page"] = 1
        if query.strip():
            recent = st.session_state.setdefault("occupation_recent", [])
            st.session_state["occupation_recent"] = [query, *(item for item in recent if item != query)][:5]
    if recent := st.session_state.get("occupation_recent"):
        with st.expander("Recent searches"):
            _text_items(recent)
            if st.button("Clear recent searches"):
                st.session_state.pop("occupation_recent", None)
                st.rerun()
    page = directory.search(query, source=source, group=group, page=st.session_state.get("occupation_page", 1),
                            page_size=PAGE_SIZE)
    if not page.results:
        st.info("No profiles match these terms. Try a shorter title or open Custom occupation.")
        return
    if page.approximate:
        st.info("No exact search results. Showing similar titles for you to review.")
    st.dataframe([
        {"Occupation": row.title, "Region": row.region, "Group": row.group or "Not in extract",
         "Code": row.code, "Matched title": row.matched_alias or ""}
        for row in page.results
    ], hide_index=True, width="stretch")
    back, current, forward = st.columns([1, 2, 1])
    if back.button("Previous", disabled=page.page <= 1, key="occupation_prev"):
        st.session_state["occupation_page"] = page.page - 1
        st.rerun()
    current.caption(f"{page.total:,} results · Page {page.page} of {page.pages}")
    if forward.button("Next", disabled=page.page >= page.pages, key="occupation_next"):
        st.session_state["occupation_page"] = page.page + 1
        st.rerun()
    labels = {item.key: f"{item.title} · {item.region}" for item in page.results}
    selection = st.selectbox("Open a profile from this page", labels, index=None, format_func=lambda key: labels.get(key, key))
    if selection and (profile := directory.profile(selection)):
        _profile(store, profile, saved)


def _compare(directory: OccupationDirectory) -> None:
    chosen = st.session_state.get(COMPARE_KEY, [])
    profiles = [profile for key in chosen if (profile := directory.profile(key))]
    if not profiles:
        st.info("Open a profile and choose Add to comparison. You can compare up to three occupations.")
        return
    rows = [
        {"Occupation": profile["title"], "Region": profile["region"], "Classification": profile["source_name"],
         "Typical work": profile["description"] or "Unavailable in this extract",
         "Published entry requirements": "\n".join(profile.get("qualifications", ())) or "Unavailable in this extract",
         "Source licensing note": profile.get("licensing") or "Check current local requirements",
         "Skills listed": ", ".join(item["label"] for item in profile.get("competencies", ())[:5]) or "Unavailable in this extract"}
        for profile in profiles
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("Comparison shows published regional profiles. Compensation, licensing eligibility, and transferable readiness require separate evidence.")
    if st.button("Clear comparison"):
        chosen.clear()
        st.rerun()


def render_explorer(store) -> None:
    directory = OccupationDirectory()
    saved = {row.get("catalog_key"): row for row in store.records("occupation")}
    mode = st.segmented_control("Explorer view", ("Browse", "Saved", "Compare", "Custom occupation"), default="Browse")
    deep_link = st.query_params.get("profile")
    try:
        if mode == "Custom occupation":
            render_custom(store, directory)
        elif mode == "Compare":
            _compare(directory)
        elif mode == "Saved":
            choices = {key: row["title"] for key, row in saved.items() if key}
            if not choices:
                st.info("Saved occupations will appear here.")
            elif key := st.selectbox("Saved occupation", choices, format_func=choices.get):
                if profile := directory.profile(key):
                    _profile(store, profile, saved)
                else:
                    st.info("This saved record is unavailable in the current source snapshot.")
                    if st.button("Remove unavailable saved profile"):
                        store.delete("occupation", saved[key]["id"])
                        st.rerun()
        elif deep_link:
            if profile := directory.profile(deep_link):
                _profile(store, profile, saved)
            else:
                st.info("This profile is unavailable in the current catalog.")
            st.page_link(PAGE, label="Back to occupation search")
        else:
            _public_browse(store, directory, saved)
    except CatalogError as exc:
        st.error(str(exc))


def render_custom(store, directory: OccupationDirectory) -> None:
    st.caption("Build a provisional profile from a real posting you provide. Saved custom entries stay in your workspace.")
    fields = {
        "title": Field("Custom occupation title", required=True),
        "description": Field("Job description or role notes", "long", required=True),
    }
    record = editor(store, "custom_occupation", "Custom occupation", fields, store.records("custom_occupation"),
                    key="custom_occupation")
    if not record:
        return
    st.subheader("Provisional role profile")
    st.text(record["title"])
    st.caption("Source · your text. Requirements and responsibilities are derived from wording in the supplied material.")
    parsed = analyze_role(record["description"], [])
    if parsed.responsibilities:
        st.markdown("**Responsibilities found in the text**")
        _text_items(parsed.responsibilities)
    if parsed.requirements:
        st.dataframe([
            {"Skill": item.skill, "Priority in posting": item.priority, "Posting wording": item.wording}
            for item in parsed.requirements
        ], hide_index=True, width="stretch")
    else:
        st.caption("The local vocabulary did not identify a clear skill. Open Job Matcher to confirm unfamiliar phrases.")
    if parsed.expectations:
        st.markdown("**Experience and qualification wording**")
        _text_items(parsed.expectations)
    candidates = directory.search(record["title"], page_size=4)
    if not candidates.results:
        generic = {"assistant", "associate", "consultant", "coordinator", "intern", "lead", "manager", "senior", "specialist"}
        terms = [term for term in normalize(record["title"]).split() if len(term) >= 4 and term not in generic]
        for term in terms[:3]:
            candidates = directory.search(term, page_size=4)
            if candidates.results:
                break
    if candidates.results:
        st.markdown("**Verified profiles with related title wording**")
        st.caption("These search results are leads to compare. The catalog has not established equivalence with your role.")
        for item in candidates.results:
            st.page_link(PAGE, label=f"{item.title} · {item.region}", query_params={"profile": item.key})
    else:
        st.caption("No close titles in this catalog. Try a broader occupation name in Browse.")
    st.page_link(PLANNING, label="Plan for this custom occupation", query_params={"target": record["title"][:160]})
    st.page_link(MATCHER, label="Open Job Matcher for more evidence")
