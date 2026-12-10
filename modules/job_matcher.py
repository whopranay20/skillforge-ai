"""Pure résumé coverage and hypothetical project impact calculations."""

from __future__ import annotations

import re
from dataclasses import dataclass

from modules.career_evidence import PREFERRED, REQUIRED, posting_segments
from modules.learning_resources import practice_for
from modules.occupation_catalog import ESCO_SKILLS, Occupation
from modules.skill_analysis import CONFIRMED, FLAG_RELATED, SKILL_CATALOG, SkillDefinition, analyze_skills, coverage_percent

UNCLEAR = "Unclear"
MATCHER_CATALOG = {
    **SKILL_CATALOG,
    **{
        name: SkillDefinition(tuple(dict.fromkeys((name, skill.label, *skill.aliases))))
        for name, skill in ESCO_SKILLS.items()
    },
    "Power BI": SkillDefinition(("Power BI", "PowerBI", "Microsoft Power BI")),
    "Tableau": SkillDefinition(("Tableau", "Tableau Desktop", "Tableau Public")),
}
PROJECT_CONTEXT = frozenset({
    "Experience", "Work Experience", "Professional Experience", "Project Experience",
    "Internship", "Internships", "Projects", "Personal Projects", "Academic Projects",
})
AMBIGUOUS = re.compile(r"\b(?:such as|for example|or|either|one of)\b|\be\.g\.|(?<=\w)\s*/\s*(?=\w)", re.IGNORECASE)


@dataclass(frozen=True)
class SkillMatch:
    skill: str
    priority: str
    job_text: tuple[str, ...]
    resume_snippet: str | None
    source_id: str | None = None
    user_confirmed: bool = False


@dataclass(frozen=True)
class Coverage:
    evidenced: int
    required: int

    @property
    def percent(self) -> int:
        return coverage_percent(self.evidenced, self.required)

    @property
    def label(self) -> str:
        return f"{self.evidenced}/{self.required} ({self.percent}%)"


@dataclass(frozen=True)
class ProjectImpact:
    title: str
    deliverable: str
    skill: str
    hypothetical: Coverage


@dataclass(frozen=True)
class JobMatch:
    skills: tuple[SkillMatch, ...]

    @property
    def coverage(self) -> Coverage | None:
        required = [item for item in self.skills if item.priority == REQUIRED]
        return Coverage(sum(item.resume_snippet is not None for item in required), len(required)) if required else None


def _phrase_key(phrase: str) -> str:
    return " ".join(re.split(r"[\s-]+", phrase.strip().casefold()))


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) is not None


def confirm_posting_skill(phrase: str, job: str, confirmed: tuple[str, ...] = ()) -> str:
    """Validate a literal skill phrase for this posting without adding résumé evidence."""
    if not 2 <= len(phrase.strip()) <= 100 or not re.fullmatch(r"[\w][\w .&/+()'’#-]*", phrase.strip()):
        raise ValueError("Enter a skill phrase of 2 to 100 characters from a single posting line.")

    label = " ".join(phrase.strip().split())
    key = _phrase_key(label)
    if not any(_contains_phrase(_phrase_key(wording), key) for _, _, wording in posting_segments(job)):
        raise ValueError("Copy a skill phrase as it appears in the posting.")

    known = analyze_skills(label, MATCHER_CATALOG, catalog=MATCHER_CATALOG)
    if any(
        evidence.flag != FLAG_RELATED
        for item in known.results
        for evidence in item.evidence
    ) or any(
        _contains_phrase(key, existing) or _contains_phrase(existing, key)
        for existing in map(_phrase_key, confirmed)
    ):
        raise ValueError("This phrase overlaps an already recognized or confirmed skill. Choose a distinct skill phrase.")
    return label


def match_job(resume: str, job: str, *, confirmed: tuple[str, ...] = ()) -> JobMatch:
    catalog = MATCHER_CATALOG.copy()
    selected: list[str] = []
    for phrase in confirmed:
        label = confirm_posting_skill(phrase, job, tuple(selected))
        selected.append(label)
        catalog[label] = SkillDefinition((label,))

    occurrences: dict[str, list[tuple[str, str]]] = {}
    for _, priority, wording in posting_segments(job):
        found = analyze_skills(wording, catalog, catalog=catalog)
        if priority not in {REQUIRED, PREFERRED} or AMBIGUOUS.search(wording):
            priority = UNCLEAR
        for item in found.results:
            if item.status == CONFIRMED:
                occurrences.setdefault(item.skill, []).append((wording, priority))
            elif any(evidence.flag != FLAG_RELATED for evidence in item.evidence):
                occurrences.setdefault(item.skill, []).append((wording, UNCLEAR))

    resume_matches = analyze_skills(
        resume, occurrences, catalog=catalog, exclude_training_only=True,
    ).confirmed
    snippets = {
        item.skill: next(
            (evidence.snippet for evidence in item.evidence if evidence.section in PROJECT_CONTEXT),
            item.evidence[0].snippet,
        )
        for item in resume_matches
    }
    matches = []
    for skill, mentions in occurrences.items():
        explicit = {priority for _, priority in mentions} - {UNCLEAR}
        priority = next(iter(explicit)) if len(explicit) == 1 else UNCLEAR
        wording = tuple(dict.fromkeys(text for text, _ in mentions))
        concept = ESCO_SKILLS.get(skill)
        matches.append(SkillMatch(
            skill, priority, wording, snippets.get(skill), concept.uri if concept else None, skill in selected,
        ))
    return JobMatch(tuple(matches))


def occupation_evidence(resume: str, occupation: Occupation) -> dict[str, str]:
    """Check résumé evidence for an occupation's curated concepts without a job score."""
    analysis = analyze_skills(
        resume, (skill.name for skill in occupation.skills), catalog=MATCHER_CATALOG, exclude_training_only=True,
    )
    return {item.skill: item.evidence[0].snippet for item in analysis.confirmed}


def preview_impact(match: JobMatch) -> ProjectImpact | None:
    current = match.coverage
    if current is None:
        return None
    for item in match.skills:
        if item.priority != REQUIRED or item.resume_snippet is not None:
            continue
        project = practice_for(item.skill)
        if project:
            return ProjectImpact(
                project.title, project.deliverable, item.skill,
                Coverage(current.evidenced + 1, current.required),
            )
    return None
