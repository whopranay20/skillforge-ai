"""Explainable comparison of a posting with evidence supplied by a learner."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import unified_diff

from modules.skill_analysis import SKILL_CATALOG, FLAG_RELATED, analyze_skills

REQUIRED = "Required"
PREFERRED = "Preferred"
UNSPECIFIED = "Priority unspecified"
DEMONSTRATED = "Demonstrated match"
TRANSFERABLE = "Possible transferable match"
GAP = "Gap"
UNKNOWN = "Not enough information"

HEADINGS = {
    "responsibilities": "Responsibilities", "key responsibilities": "Responsibilities",
    "what you'll do": "Responsibilities", "what you will do": "Responsibilities",
    "duties": "Responsibilities", "about the role": "Responsibilities",
    "required": REQUIRED, "required skills": REQUIRED, "requirements": REQUIRED,
    "minimum qualifications": REQUIRED, "must have": REQUIRED, "required qualifications": REQUIRED,
    "must have skills": REQUIRED, "essential skills": REQUIRED, "minimum requirements": REQUIRED,
    "preferred": PREFERRED, "preferred skills": PREFERRED, "preferred qualifications": PREFERRED,
    "nice to have": PREFERRED, "bonus": PREFERRED, "desirable": PREFERRED,
    "nice to have skills": PREFERRED, "desirable skills": PREFERRED,
    "skills": UNSPECIFIED, "qualifications": UNSPECIFIED,
    "experience": "Experience", "experience expectations": "Experience",
    "benefits": UNSPECIFIED, "about us": UNSPECIFIED,
}
EXPERIENCE = re.compile(r"\byears?\b|\bdegree\b|\bdiploma\b|\bcertif(?:icate|ication)\b|\blicen[cs]e\b|\bexperience\s+(?:with|in)\b", re.I)
PREFER = re.compile(r"\b(?:preferred|nice[- ]to[- ]have|bonus|desirable|optional)\b", re.I)
NON_REQUIRED = re.compile(r"\bnot\s+(?:required|essential|mandatory)\b", re.I)
RESPONSIBILITY = re.compile(r"^(?:help|develop|manage|prepare|maintain|support|build|coordinate|analyze|design|lead|deliver)\b", re.I)
REQUIRE = re.compile(r"\b(?:required|must[- ]have|must know|minimum qualifications?|essential)\b", re.I)
ALTERNATIVE = re.compile(
    r"\b(?:such as|for example|or|either|one of)\b|\be\.g\.|(?<=\w)\s*/\s*(?=\w)",
    re.IGNORECASE,
)
SLASH_SKILL = re.compile(r"\b(?:CI/CD|TCP/IP|UI/UX|I/O)\b", re.IGNORECASE)


def posting_priority(priorities) -> str:
    explicit = set(priorities) & {REQUIRED, PREFERRED}
    return next(iter(explicit)) if len(explicit) == 1 else UNSPECIFIED


TRANSFER = {
    "SQL": [("Excel", "Tabular analysis may transfer. Show an example of writing a query.")],
    "Python": [("JavaScript", "Programming concepts may transfer. Show an example in Python.")],
    "Data Visualization": [("Excel", "Interpreting tables and charts may transfer. Show a visual designed for an audience.")],
    "Project coordination": [("Event planning", "Scheduling and coordination may transfer. Show how you managed dependencies.")],
}


@dataclass(frozen=True)
class Requirement:
    skill: str
    priority: str
    wording: str
    status: str
    evidence: str


@dataclass(frozen=True)
class RoleAnalysis:
    responsibilities: tuple[str, ...]
    expectations: tuple[str, ...]
    requirements: tuple[Requirement, ...]
    questions: tuple[str, ...]


def posting_segments(text: str):
    """Yield clause text with a priority grounded in clear wording."""
    section = UNSPECIFIED
    for raw in re.split(r"[\n;•]+|(?<![eE]\.[gG]\.)(?<![iI]\.[eE]\.)(?<=[.!?])\s+(?=[A-Z])", text):
        line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", raw).strip()
        if not line:
            continue
        label, colon, body = line.partition(":")
        label = re.sub(r"[\s-]+", " ", label.strip().casefold().replace("’", "'")).rstrip(" –")
        heading = HEADINGS.get(label)
        if heading:
            section = heading
            line = body.strip() if colon else ""
        if not line:
            continue
        preferred = PREFER.search(line)
        required = REQUIRE.search(NON_REQUIRED.sub("", line))
        not_required = NON_REQUIRED.search(line)
        if required and (preferred or not_required):
            priority = UNSPECIFIED
        elif preferred:
            priority = PREFERRED
        elif required:
            priority = REQUIRED
        elif not_required:
            priority = UNSPECIFIED
        else:
            priority = section
        if ALTERNATIVE.search(SLASH_SKILL.sub("", line)):
            priority = UNSPECIFIED
        yield section, priority, line


def _sources(records: list[dict], resume: str):
    names = set()
    sources = []
    for record in records:
        kind = record["kind"]
        if kind == "skill":
            names.add(record["title"])
            if record.get("evidence", "").strip():
                sources.append(("Skills inventory", record["evidence"]))
        if kind in {"experience", "project"}:
            fields = ("details", "accomplishment") if kind == "experience" else ("process", "outcome")
            body = "\n".join(record.get(field, "") for field in fields).strip()
            if body:
                sources.append(("Profile experience" if kind == "experience" else "Portfolio", body))
    if resume.strip():
        sources.append(("Reviewed resume", resume))
    return names, sources


def _evidence(requirements: list[str], records: list[dict], resume: str):
    names, sources = _sources(records, resume)
    candidates = list(dict.fromkeys([*requirements, *(skill for pairs in TRANSFER.values() for skill, _ in pairs)]))
    demonstrated = {}
    tentative = {}
    listed = {name.casefold() for name in names}
    for origin, body in sources:
        analysis = analyze_skills(body, candidates, exclude_training_only=True)
        for result in analysis.confirmed:
            snippet = next((item.snippet for item in result.evidence
                            if origin != "Reviewed resume" or item.section not in {"Skills", "Technical Skills"}
                            and re.search(r"\b(?:used|built|made|managed|led|created|wrote|designed|applied|developed|with|using)\b", item.snippet, re.I)), None)
            if snippet:
                demonstrated.setdefault(result.skill, f"{origin} · {snippet}")
            else:
                listed.add(result.skill.casefold())
        for result in analysis.uncertain:
            for item in result.evidence:
                if item.flag == FLAG_RELATED:
                    tentative.setdefault(result.skill, f"{origin} · {item.snippet}")
    return demonstrated, tentative, listed, bool(sources)


def compare_skills(requested: list[tuple[str, str, str]], records: list[dict], resume: str = "") -> tuple[Requirement, ...]:
    demonstrated, tentative, listed, supplied = _evidence([skill for skill, _, _ in requested], records, resume)
    output = []
    for skill, priority, wording in requested:
        if skill in demonstrated:
            status, evidence = DEMONSTRATED, demonstrated[skill]
        elif skill in tentative:
            status, evidence = TRANSFERABLE, tentative[skill]
        elif related := next(((name, note) for name, note in TRANSFER.get(skill, ()) if name in demonstrated), None):
            status, evidence = TRANSFERABLE, f"{demonstrated[related[0]]} · {related[1]}"
        elif not supplied or skill.casefold() in listed:
            status, evidence = UNKNOWN, "Add a specific example so this skill can be assessed."
        else:
            status, evidence = GAP, "The supplied examples do not show this skill."
        output.append(Requirement(skill, priority, wording, status, evidence))
    return tuple(output)


def analyze_role(description: str, records: list[dict], resume: str = "") -> RoleAnalysis:
    general_skills = (
        "Customer service", "Communication", "Project coordination", "Scheduling", "Event planning",
        "Research", "Writing", "Budgeting", "Data Analysis", "Data entry", "Salesforce", "Figma",
    )
    names = [*SKILL_CATALOG, *general_skills, *(record["title"] for record in records if record["kind"] == "skill")]
    names = list({name.casefold(): name for name in reversed(names)}.values())
    responsibilities = []
    expectations = []
    skills = {}
    for section, priority, line in posting_segments(description):
        if section == "Responsibilities" or section == UNSPECIFIED and RESPONSIBILITY.search(line):
            responsibilities.append(line)
        if section == "Experience" or EXPERIENCE.search(line):
            expectations.append(line)
        for result in analyze_skills(line, names).confirmed:
            skills.setdefault(result.skill, []).append((priority, line))
    requirements = compare_skills([
        (skill, posting_priority(priority for priority, _ in mentions),
         "\n".join(dict.fromkeys(line for _, line in mentions)))
        for skill, mentions in skills.items()
    ], records, resume)
    questions = []
    if any(item.priority == UNSPECIFIED for item in requirements) or not requirements:
        questions.append("Which skills should someone bring on day one, and which can they learn on the job?")
    if any(item.priority == REQUIRED and item.status != DEMONSTRATED for item in requirements):
        questions.append("Would an example from a related tool, project, or volunteer role meet any of the must-have criteria?")
    if expectations:
        questions.append("How do you evaluate practical experience alongside the listed experience expectations?")
    questions.append("What would a successful first month in this role look like?")
    return RoleAnalysis(tuple(dict.fromkeys(responsibilities)), tuple(dict.fromkeys(expectations)), requirements, tuple(questions))


def interview_questions(analysis: RoleAnalysis) -> dict[str, str]:
    skill = next((item.skill for item in analysis.requirements if item.priority == REQUIRED),
                 analysis.requirements[0].skill if analysis.requirements else "")
    responsibility = analysis.responsibilities[0] if analysis.responsibilities else ""
    return {
        "Experience": "Tell me about a relevant task you owned. What did you do, and what happened?",
        "Skills": f"Describe a time you used {skill}. How did you check your work?" if skill
        else "Which skill would you bring to this role? Walk through a specific example.",
        "Scenarios": f"How would you approach this responsibility with limited time? {responsibility}" if responsibility
        else "How would you clarify priorities when two important tasks are due together?",
        "Motivation": "What draws you to this role, and which part would you like to develop?",
    }


def answer_feedback(answer: str, category: str, question: str) -> tuple[str, ...]:
    words = re.findall(r"\b\w+\b", answer.lower())
    if not words:
        return ("Start with a few sentences about your own experience.",)
    feedback = []
    if len(words) < 35:
        feedback.append("Add enough context for someone outside your team to understand what was at stake.")
    if len(words) > 225:
        feedback.append("Trim background details and lead with the example that answers the question.")
    if not re.search(r"\b(?:i|my)\b", answer, re.I):
        feedback.append("Make your own contribution clear by naming one action you took.")
    if not re.search(r"\b(?:result|outcome|learned|improved|reduced|finished|noticed|verified)\b|\d", answer, re.I):
        feedback.append("Describe what happened, how you checked it, or what you learned. Use a number only if you can support it.")
    if category in {"Skills", "Scenarios"}:
        question_terms = set(re.findall(r"\b[a-z]{4,}\b", question.lower())) - {"describe", "time", "used", "what", "could", "would", "this", "with", "your"}
        if question_terms and not question_terms.intersection(words):
            feedback.append("Tie the example to a skill or responsibility named in the question.")
    return tuple(feedback) or ("Read the example aloud. Check that the first sentence answers the question and the outcome follows your action.",)


def change_preview(original: str, proposed: str) -> str:
    return "\n".join(unified_diff(original.splitlines(), proposed.splitlines(),
                                 fromfile="Original", tofile="Draft", lineterm=""))


def posting_details(description: str) -> dict[str, tuple[str, ...]]:
    sections = {}
    for section, priority, line in posting_segments(description):
        label = priority if priority in {REQUIRED, PREFERRED} or section in {REQUIRED, PREFERRED} else section
        sections.setdefault(label, []).append(line)
    return {label: tuple(dict.fromkeys(lines)) for label, lines in sections.items()}


def draft_from_evidence(kind: str, original: str, target: str = "") -> str:
    source = original.strip()
    if not source:
        return ""
    if kind == "Cover letter":
        interest = f"I am interested in the {target} opportunity." if target else "I am interested in this opportunity."
        return (
            f"Hello,\n\n{interest} I would like to share an example of my work.\n\n"
            f"{source}\n\nThank you for considering my application."
        )
    if kind == "Professional summary":
        return "Relevant experience\n\n" + source
    lines = [line.strip().lstrip("•-* ").strip() for line in source.splitlines() if line.strip()]
    return "\n".join(f"• {line}" for line in lines if line)
