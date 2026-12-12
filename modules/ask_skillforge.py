"""Local, consent-gated guidance and official search destinations for Ask SkillForge."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Callable
from urllib.parse import urlencode

from modules.job_matcher import MATCHER_CATALOG
from modules.occupation_catalog import SAMPLE_DIR
from modules.skill_analysis import analyze_skills

CATALOG = json.loads((SAMPLE_DIR / "ask_skillforge.json").read_text(encoding="utf-8"))
CHECKED_ON = CATALOG["checked_on"]
LINKEDIN_SEARCH = "https://www.linkedin.com/jobs/search/"
LINKEDIN_GUIDE = "https://www.linkedin.com/help/linkedin/answer/a508610"
EURES_SEARCH = "https://europa.eu/eures/portal/jv-se/home?lang=en"
EURES_GUIDE = "https://eures.europa.eu/eures-services/help-and-support_en"

REMOTE = "Remote only"
ONSITE = "On-site or hybrid"
ANY_WORK_MODE = "Open to either"
ANYWHERE = "No country preference"
INTERNSHIP = "Internship"
MASTER = "Master’s"
FINISHING = "Still finishing my degree"
COMPLETED = "Degree completed"
FULL_FUNDING = "Tuition and living-cost funding needed"
TUITION_FUNDING = "Tuition funding needed"
NO_FUNDING = "No funding needed"
JOB_COUNTRIES = (
    "India", "United Kingdom", "United States", "Canada", "Australia", "Germany", "Ireland",
    "Netherlands", "Finland", "Belgium", "France", "Spain", "Austria", "Italy", "Sweden",
)
EURES_COUNTRIES = frozenset(JOB_COUNTRIES[5:])
STUDY_COUNTRIES = tuple(sorted({country for item in CATALOG["programmes"] for country in item["countries"]}))
STUDY_FIELDS = tuple(sorted({field for item in CATALOG["programmes"] for field in item["fields"]}))
EXPERIENCE = (INTERNSHIP, "Entry level", "Mid or senior level")


@dataclass(frozen=True)
class Role:
    skills: tuple[str, ...]
    adjacent: tuple[str, ...] = ()


ROLES = {
    "Data Analyst": Role(("SQL", "Excel", "Power BI"), ("Reporting Analyst", "Business Intelligence Analyst")),
    "Reporting Analyst": Role(("Excel", "SQL", "Data Visualization")),
    "Business Intelligence Analyst": Role(("Power BI", "SQL", "Tableau")),
    "Data Scientist": Role(("Python", "Statistics", "Machine Learning"), ("Data Analyst",)),
    "Data Engineer": Role(("SQL", "Python", "ETL"), ("Data Analyst",)),
    "Software Developer": Role(("Git", "Python", "APIs")),
    "Graphic Designer": Role(("Graphic design", "Adobe Illustrator", "Follow a brief")),
    "Sales Associate": Role(("Identify customer needs", "Product selection guidance", "Operate cash register")),
    "Project Coordinator": Role(("Project coordination", "Scheduling")),
    "Customer Service Representative": Role(("Customer service", "Active listening")),
}
ROLE_ALIASES = {"bi analyst": "Business Intelligence Analyst", "software engineer": "Software Developer"}
EXPERIENCE_FILTER = {"Entry level": "2", "Mid or senior level": "4"}


@dataclass(frozen=True)
class SearchLead:
    provider: str
    title: str
    url: str
    source_url: str
    fit: str
    gap: str
    next_action: str
    checked_on: str = CHECKED_ON


def _known_role(value: str) -> str | None:
    key = " ".join(value.casefold().split())
    return ROLE_ALIASES.get(key) or next((role for role in ROLES if role.casefold() == key), None)


def _linkedin_url(role: str | None, country: str, mode: str, experience: str) -> str:
    # Only known role names, country names, and mapped filter values cross this boundary.
    query = {}
    if role in ROLES:
        query["keywords"] = f"{role} Internship" if experience == INTERNSHIP else role
    if country in JOB_COUNTRIES:
        query["location"] = country
    if mode == REMOTE:
        query["f_WT"] = "2"
    elif mode == ONSITE:
        query["f_WT"] = "1,3"
    if experience == INTERNSHIP:
        query["f_JT"] = "I"
    elif experience in EXPERIENCE_FILTER:
        query["f_E"] = EXPERIENCE_FILTER[experience]
    return f"{LINKEDIN_SEARCH}?{urlencode(query)}" if query else LINKEDIN_SEARCH


def allowed_resume_text(permission: bool, reader: Callable[[], str]) -> str:
    return reader() if permission else ""


def resume_skill_signals(resume_text: str, skills: tuple[str, ...]) -> tuple[str, ...]:
    if not resume_text.strip():
        return ()
    result = analyze_skills(resume_text, skills, catalog=MATCHER_CATALOG, exclude_training_only=True)
    return tuple(item.skill for item in result.confirmed)


def _job_action(earliest: date | None, deadline: date | None) -> str:
    later = f"from {earliest.isoformat()}" if earliest else "on your preferred schedule"
    if deadline:
        later += f" and by {deadline.isoformat()}"
    return f"Check the employer’s posting for a start {later}, role eligibility and any explicit work-authorisation requirements."


def job_searches(
    *, target: str, country: str, mode: str, experience: str,
    earliest: date | None, deadline: date | None, resume_text: str = "",
) -> tuple[SearchLead, ...]:
    role = _known_role(target)
    employment = "internships" if experience == INTERNSHIP else f"{experience.lower()} positions"
    mode_text = "remote " if mode == REMOTE else "on-site or hybrid " if mode == ONSITE else ""
    region = f" in {country}" if country in JOB_COUNTRIES else ""
    action = _job_action(earliest, deadline)
    searches = []
    roles = (role, *ROLES[role].adjacent) if role else (None,)
    for name in roles[:2 if country in EURES_COUNTRIES else 3]:
        skills = ROLES[name].skills if name else ()
        signals = resume_skill_signals(resume_text, skills)
        gap = next((skill for skill in skills if skill not in signals), None)
        role_text = f"{name} " if name else ""
        fit = f"This search targets {mode_text}{role_text}{employment}{region}."
        if signals:
            fit += f" Your résumé mentions {signals[0]}."
        if gap and resume_text.strip():
            gap_note = f"The résumé has no clear evidence for {gap}. Check whether a specific posting requires it."
        elif gap:
            gap_note = f"Check whether the role asks for {gap} and prepare an example if it does."
        else:
            gap_note = "Check the specific role’s required experience and portfolio evidence."
        if name is None or (country not in JOB_COUNTRIES and country != ANYWHERE):
            manual = "Enter any custom role or region directly on the provider site. "
        else:
            manual = ""
        title = f"{name} search" if name else "Search with your work preferences"
        searches.append(SearchLead(
            "LinkedIn Jobs", title, _linkedin_url(name, country, mode, experience), LINKEDIN_GUIDE,
            fit, gap_note, manual + action,
        ))
    if country in EURES_COUNTRIES:
        searches.append(SearchLead(
            "EURES", "European regional job search", EURES_SEARCH, EURES_GUIDE,
            f"{country} is covered by the European public employment network.",
            "Remote arrangements and permitted hiring locations depend on the employer.",
            f"Set the occupation and country filters on EURES. {action}",
        ))
    return tuple(searches)


def programme_matches(field: str, degree: str, countries: tuple[str, ...]) -> list[dict]:
    if degree != MASTER:
        return []
    field = field.strip().casefold()
    requested = {name.casefold() for name in countries} - {ANYWHERE.casefold()}
    return [
        row for row in CATALOG["programmes"]
        if field in {item.casefold() for item in row["fields"]}
        and (not requested or requested.intersection(name.casefold() for name in row["countries"]))
    ]


def programme_timeline(
    programme: dict, degree_stage: str, graduation: date | None, funding: str, today: date,
) -> tuple[str, ...]:
    notes = []
    grant_deadline = date.fromisoformat(programme["award_deadline"])
    if funding != NO_FUNDING and today >= grant_deadline:
        status = (
            "has passed. Check the programme for a later intake or verified funding round."
            if today > grant_deadline else "is today. Check the exact closing time and time zone."
        )
        notes.append(f"The published full-funding deadline {status}")
    if degree_stage == FINISHING:
        if deadline := programme["degree_proof_deadline"]:
            proof_date = date.fromisoformat(deadline)
            if graduation and graduation > proof_date:
                notes.append("Your expected graduation is after the listed final degree document deadline.")
            elif graduation:
                notes.append("Your expected graduation is by the listed deadline. Confirm when your institution can issue the official documents.")
            else:
                notes.append("Compare your expected graduation and document issue dates with the final degree document deadline.")
        else:
            notes.append("The final degree-proof deadline for this grant round is unverified in the catalog. Confirm it before applying.")
    return tuple(notes)


def budget_note(programme: dict, budget: int, funding: str) -> str:
    low, high = programme["minimum_annual_fee_eur"], programme["maximum_annual_fee_eur"]
    if low is None or high is None:
        return "Confirm your fee category. Budget fit depends on your assigned fees and any award."
    if budget < low:
        return f"Your €{budget:,} annual tuition budget is below the published self-funded fee. You would need an award or another funding source."
    if budget < high:
        return f"Your €{budget:,} annual tuition budget depends on the programme’s fee category."
    if funding == FULL_FUNDING:
        return "The published tuition fee is within your budget. Check whether an award covers the living costs you need."
    return "The stated tuition budget can cover the published fee. Budget separately for travel and living costs."
