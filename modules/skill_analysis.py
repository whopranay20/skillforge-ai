"""Evidence-backed skill detection for SkillForge AI.

This is a transparent, rule-based matcher.  It is *keyword matching with some
context rules*, not machine learning, and the UI says so.

How a skill is classified
-------------------------
For each target skill we search the resume for:

* **aliases**  - wording that directly names the skill (e.g. "JS" for JavaScript).
* **related terms** - wording that *suggests* the skill but does not prove it
  (e.g. "scikit-learn" for Machine Learning, "GitHub" for Git).

Then:

* ``confirmed``  - at least one alias match with no negative/learning cue.
* ``uncertain``  - aliases appear only in a negative or "want to learn" context,
                   OR only related terms were found.  Never counted automatically;
                   the user decides.
* ``missing``    - nothing found.

Matching rules
--------------
* Whole-word only: "Java" does not match "JavaScript", "SQL" does not match "NoSQL".
* Case-insensitive, except short ambiguous abbreviations (ML, JS, API, DSA).
* Spaces and hyphens are interchangeable ("machine-learning", line breaks).
* No stemming: plurals/variants must be listed as aliases.

Known limitations
-----------------
* Negative/learning cues are simple patterns over the words just before a skill
  in the same sentence.  They will occasionally misfire in both directions,
  which is why flagged skills go to the user for review instead of being
  silently dropped.
* Wording not in the catalog is not detected.  Absence of a match does not mean
  the person lacks the skill.
* Nothing here is logged, stored, or sent anywhere.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from collections.abc import Mapping
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Tuple

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
CONFIRMED = "confirmed"
UNCERTAIN = "uncertain"
MISSING = "missing"

FLAG_NEGATED = "negated"
FLAG_HYPOTHETICAL = "hypothetical"
FLAG_RELATED = "related"

MAX_EVIDENCE_PER_SKILL = 3
SNIPPET_MAX_CHARS = 180
_CONTEXT_LOOKBACK_CHARS = 200

# Abbreviations and ordinary words that would cause false positives if matched
# case-insensitively (for example the verb "react" vs the React library).
CASE_SENSITIVE_TERMS = frozenset(
    {
        "ML", "JS", "API", "APIs", "DSA",
        # Added for the Career Roadmap skills:
        "React", "JSX", "LSTM", "AUC", "TDD", "OOP", "OOPs", "PKI", "TLS", "SSL",
        "AES", "RSA", "XSS", "CSRF", "SIEM", "ELK", "IDS", "IPS", "SOC", "CTF",
    }
)


# --------------------------------------------------------------------------- #
# Skill catalog
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SkillDefinition:
    """Wording that names a skill (``aliases``) or merely hints at it (``related``)."""

    aliases: Tuple[str, ...]
    related: Tuple[str, ...] = ()


SKILL_CATALOG: Dict[str, SkillDefinition] = {
    "Python": SkillDefinition(("Python", "Python3", "Python 3"), ("Django", "Flask", "FastAPI")),
    "SQL": SkillDefinition(
        ("SQL", "MySQL", "PostgreSQL", "Postgres", "SQLite"),
        ("relational database", "RDBMS", "DBMS"),
    ),
    "Machine Learning": SkillDefinition(
        ("Machine Learning", "ML"),
        ("scikit-learn", "sklearn", "TensorFlow", "PyTorch", "Keras", "neural network"),
    ),
    "Statistics": SkillDefinition(
        ("Statistics", "Statistical analysis", "Statistical modeling", "Statistical modelling"),
        ("hypothesis testing", "regression analysis", "probability"),
    ),
    "Pandas": SkillDefinition(("Pandas",)),
    "NumPy": SkillDefinition(("NumPy",)),
    "Data Visualization": SkillDefinition(
        ("Data Visualization", "Data Visualisation", "Data Viz"),
        ("Matplotlib", "Seaborn", "Plotly", "Tableau", "Power BI"),
    ),
    "Linux": SkillDefinition(("Linux",), ("Ubuntu", "Kali", "Bash", "shell scripting", "command line")),
    # Plain "networking" is ambiguous ("networking events"), so it is only a related term.
    "Networking": SkillDefinition(
        ("Computer Networks", "Computer Networking", "Network Administration", "TCP/IP"),
        ("Networking", "Wireshark", "Cisco", "DNS", "firewall"),
    ),
    "Cybersecurity": SkillDefinition(
        ("Cybersecurity", "Cyber Security", "Information Security", "InfoSec"),
        ("Network Security", "SIEM"),
    ),
    "Ethical Hacking": SkillDefinition(
        ("Ethical Hacking", "Penetration Testing", "Pentesting", "Pen Testing"),
        ("CTF", "Capture the Flag", "Metasploit", "Burp Suite", "Nmap"),
    ),
    "Incident Response": SkillDefinition(
        ("Incident Response", "Incident Handling"), ("SOC", "SIEM", "Forensics")
    ),
    "Java": SkillDefinition(("Java",), ("Spring Boot", "JVM")),
    "JavaScript": SkillDefinition(
        ("JavaScript", "Java Script", "JS", "ECMAScript"), ("Node.js", "React", "TypeScript")
    ),
    "Git": SkillDefinition(("Git",), ("GitHub", "GitLab", "version control")),
    "Data Structures": SkillDefinition(("Data Structures", "Data Structure", "DSA")),
    "Algorithms": SkillDefinition(
        ("Algorithms", "Algorithm Design", "DSA"),
        ("Algorithm", "LeetCode", "competitive programming"),
    ),
    "APIs": SkillDefinition(
        ("API", "APIs", "REST API", "REST APIs", "RESTful API", "RESTful APIs"),
        ("REST", "RESTful", "FastAPI", "Flask", "Postman", "GraphQL"),
    ),
}

# --------------------------------------------------------------------------- #
# Catalog additions for the Career Roadmap engine (modules/career_roadmap.py).
#
# These 14 skills were NOT in the original 18-skill catalog.  Each is needed by
# at least one of the six roadmap careers.  The same rules apply as above:
# ``aliases`` name the skill directly; ``related`` terms only suggest it and
# are never counted without the user's confirmation.
# --------------------------------------------------------------------------- #
SKILL_CATALOG.update(
    {
        "Excel": SkillDefinition(
            ("Excel", "Microsoft Excel", "MS Excel"),
            ("spreadsheet", "Google Sheets", "pivot table"),
        ),
        "Data Cleaning": SkillDefinition(
            (
                "Data Cleaning", "Data Cleansing", "Data Wrangling",
                "Data Preprocessing", "Data Pre-processing",
            ),
            ("missing values", "outliers"),
        ),
        "Deep Learning": SkillDefinition(
            ("Deep Learning",),
            ("neural networks", "convolutional neural network", "LSTM", "TensorFlow", "PyTorch", "Keras"),
        ),
        "Model Evaluation": SkillDefinition(
            ("Model Evaluation", "Cross-Validation", "Hyperparameter Tuning", "Confusion Matrix"),
            ("F1-score", "train-test split", "train/test split", "ROC curve", "AUC"),
        ),
        "Model Deployment": SkillDefinition(
            ("Model Deployment", "Model Serving", "MLOps", "ML Deployment"),
            ("Docker", "FastAPI", "Flask", "Streamlit Cloud"),
        ),
        "Docker": SkillDefinition(
            ("Docker", "Dockerfile", "Containerization", "Containerisation"),
            ("Kubernetes", "K8s"),
        ),
        "HTML & CSS": SkillDefinition(
            ("HTML", "CSS", "HTML5", "CSS3"),
            ("Bootstrap", "Tailwind", "responsive design"),
        ),
        "React": SkillDefinition(
            ("React", "React.js", "ReactJS"),
            ("Next.js", "Redux", "JSX"),
        ),
        "Backend Development": SkillDefinition(
            (
                "Backend Development", "Back-end Development", "Backend Developer",
                "Node.js", "Express.js", "Django", "Flask", "FastAPI", "Spring Boot",
            ),
            ("server-side",),
        ),
        "Testing": SkillDefinition(
            (
                "Unit Testing", "Integration Testing", "Software Testing", "pytest",
                "unittest", "Test-Driven Development", "TDD",
            ),
            ("Jest", "Selenium", "test cases"),
        ),
        "Object-Oriented Programming": SkillDefinition(
            ("Object-Oriented Programming", "Object-Oriented Design", "OOP", "OOPs"),
            ("inheritance", "polymorphism"),
        ),
        "Cryptography": SkillDefinition(
            ("Cryptography", "Encryption", "PKI", "Public Key Infrastructure"),
            ("TLS", "SSL", "hashing", "AES", "RSA"),
        ),
        "Web Security": SkillDefinition(
            (
                "Web Security", "Web Application Security", "OWASP", "XSS",
                "Cross-Site Scripting", "SQL Injection", "CSRF",
            ),
            ("Burp Suite", "secure coding"),
        ),
        "Security Monitoring": SkillDefinition(
            (
                "Security Monitoring", "SIEM", "Splunk", "Log Analysis",
                "SOC Analyst", "Threat Detection",
            ),
            ("Wazuh", "ELK", "IDS", "IPS"),
        ),
    }
)

CAREER_SKILLS: Dict[str, List[str]] = {
    "AI / Data Science": [
        "Python", "SQL", "Machine Learning", "Statistics",
        "Pandas", "NumPy", "Data Visualization",
    ],
    "Cybersecurity": [
        "Linux", "Python", "Networking", "SQL",
        "Cybersecurity", "Ethical Hacking", "Incident Response",
    ],
    "Software Development": [
        "Python", "Java", "JavaScript", "SQL",
        "Git", "Data Structures", "Algorithms", "APIs",
    ],
}


# --------------------------------------------------------------------------- #
# Result types
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Evidence:
    """One place in the resume where a skill-related term was found."""

    snippet: str  # the resume line containing the match (trimmed)
    matched_text: str  # the exact wording that matched
    section: Optional[str]  # nearest heading above it, e.g. "Projects", if any
    flag: Optional[str]  # None, FLAG_NEGATED, FLAG_HYPOTHETICAL or FLAG_RELATED


@dataclass(frozen=True)
class SkillResult:
    skill: str
    status: str  # CONFIRMED, UNCERTAIN or MISSING
    evidence: Tuple[Evidence, ...]
    reason: str  # human-readable explanation for UNCERTAIN / MISSING


@dataclass(frozen=True)
class AnalysisResult:
    career: str
    results: Tuple[SkillResult, ...]

    def with_status(self, status: str) -> Tuple[SkillResult, ...]:
        return tuple(r for r in self.results if r.status == status)

    @property
    def confirmed(self) -> Tuple[SkillResult, ...]:
        return self.with_status(CONFIRMED)

    @property
    def uncertain(self) -> Tuple[SkillResult, ...]:
        return self.with_status(UNCERTAIN)

    @property
    def missing(self) -> Tuple[SkillResult, ...]:
        return self.with_status(MISSING)


# --------------------------------------------------------------------------- #
# Pattern building
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=4096)
def _term_pattern(term: str) -> "re.Pattern[str]":
    """Whole-word pattern for ``term`` (spaces/hyphens interchangeable)."""
    tokens = [re.escape(t) for t in re.split(r"[\s\-]+", term.strip()) if t]
    body = r"[\s\-]+".join(tokens)
    flags = 0 if term in CASE_SENSITIVE_TERMS else re.IGNORECASE
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", flags)


@dataclass(frozen=True)
class _Hit:
    start: int
    end: int
    text: str


def _find_hits(text: str, terms: Iterable[str]) -> List[_Hit]:
    """All non-overlapping matches of any term; longer matches win overlaps."""
    hits: List[_Hit] = []
    for term in terms:
        for match in _term_pattern(term).finditer(text):
            hits.append(_Hit(match.start(), match.end(), match.group(0)))
    hits.sort(key=lambda h: (h.start, -(h.end - h.start)))
    kept: List[_Hit] = []
    last_end = -1
    for hit in hits:
        if hit.start >= last_end:
            kept.append(hit)
            last_end = hit.end
    return kept


# --------------------------------------------------------------------------- #
# Context rules (negative / "want to learn")
# --------------------------------------------------------------------------- #
_BOUNDARY = re.compile(r"[!?;\n\u2022|]|\.(?=\s)")
_WORDS_BEFORE_SKILL = r"(?:\s+[\w'\-+#/.]+){0,5}\s*$"

_NOT_ONLY = re.compile(r"\bnot\s+only\b")
_NEGATIVE = re.compile(
    r"\b(?:no|not|never|without|zero|lack(?:s|ed|ing)?(?:\s+of)?|"
    r"(?:have|has|had|do|does|did|is|are|was|were|ca|wo|could|would|should)n['’]t)\b"
    + _WORDS_BEFORE_SKILL
)
_HYPOTHETICAL = re.compile(
    r"\b(?:(?:want|wants|wanted|plan|plans|planned|planning|hope|hoping|looking|eager|"
    r"aim|aiming|intend|intending|going)\s+to"
    r"|interested\s+in"
    r"|(?:currently|now|still|am|i'm)\s+(?:learning|studying))\b" + _WORDS_BEFORE_SKILL
)


_ENROLLED = re.compile(
    r"\b(?:enrolled|signed up|registered)\s+(?:in|for)\b" + _WORDS_BEFORE_SKILL
)
_COURSE_BEFORE = re.compile(
    r"\b(?:completed|took|attended|finished)\b[^.!?;\n]{0,50}\b(?:course|training|class|module|tutorial)\b"
    + _WORDS_BEFORE_SKILL
)
_COURSE_VERB = re.compile(r"\b(?:completed|took|attended|finished)\b" + _WORDS_BEFORE_SKILL)
_COURSE_AFTER = re.compile(r"^\s+(?:course|training|class|module|tutorial)\b")


def _training_only(text: str, hit: _Hit) -> bool:
    before = _BOUNDARY.split(text[max(0, hit.start - 120):hit.start])[-1].lower()
    after = text[hit.end:hit.end + 24].lower()
    return bool(
        _ENROLLED.search(before) or _COURSE_BEFORE.search(before)
        or (_COURSE_VERB.search(before) and _COURSE_AFTER.match(after))
    )


def _context_flag(text: str, start: int) -> Optional[str]:
    """Look at the words before a match, within its sentence, for a cue."""
    segment = text[max(0, start - _CONTEXT_LOOKBACK_CHARS):start]
    last = None
    for last in _BOUNDARY.finditer(segment):
        pass
    window = (segment[last.end():] if last else segment).lower()

    if _NEGATIVE.search(window) and not _NOT_ONLY.search(window):
        return FLAG_NEGATED
    if _HYPOTHETICAL.search(window):
        return FLAG_HYPOTHETICAL
    return None


# --------------------------------------------------------------------------- #
# Sections and snippets
# --------------------------------------------------------------------------- #
_HEADING_NAMES = frozenset(
    {
        "skills", "technical skills", "core skills", "key skills",
        "projects", "academic projects", "personal projects", "project experience",
        "experience", "work experience", "professional experience",
        "internship", "internships", "education", "certifications", "certification",
        "achievements", "summary", "objective", "profile",
    }
)


def _find_headings(text: str) -> List[Tuple[int, str]]:
    """(offset, label) for every line that is exactly a known section heading."""
    headings: List[Tuple[int, str]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        label = line.strip().rstrip(":").strip()
        if label and label.lower() in _HEADING_NAMES:
            headings.append((offset, label.title()))
        offset += len(line)
    return headings


def _section_for(headings: List[Tuple[int, str]], position: int) -> Optional[str]:
    index = bisect.bisect_right([h[0] for h in headings], position) - 1
    return headings[index][1] if index >= 0 else None


def _snippet(text: str, hit: _Hit) -> str:
    """The resume line containing the hit, whitespace-collapsed and length-capped."""
    line_start = text.rfind("\n", 0, hit.start) + 1
    line_end = text.find("\n", hit.end)
    line_end = len(text) if line_end == -1 else line_end
    line = text[line_start:line_end]
    rel = hit.start - line_start
    if len(line) > SNIPPET_MAX_CHARS:
        begin = max(0, rel - SNIPPET_MAX_CHARS // 2)
        end = min(len(line), begin + SNIPPET_MAX_CHARS)
        line = ("\u2026" if begin > 0 else "") + line[begin:end] + ("\u2026" if end < len(line) else "")
    return " ".join(line.split())


def _make_evidence(
    text: str, hit: _Hit, flag: Optional[str], headings: List[Tuple[int, str]]
) -> Evidence:
    return Evidence(_snippet(text, hit), hit.text, _section_for(headings, hit.start), flag)


def _distinct(evidence: List[Evidence]) -> Tuple[Evidence, ...]:
    """Drop repeats of the same line and cap the list length."""
    seen = set()
    unique: List[Evidence] = []
    for item in evidence:
        if item.snippet in seen:
            continue
        seen.add(item.snippet)
        unique.append(item)
        if len(unique) == MAX_EVIDENCE_PER_SKILL:
            break
    return tuple(unique)


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #
_REASON_NEGATED = "Mentioned only in a negative context (for example, \"no experience with\u2026\")."
_REASON_HYPOTHETICAL = "Mentioned only as something you want to learn or are currently learning."
_REASON_MIXED = "Mentioned only in negative or learning contexts."
_REASON_MISSING = "No mention found."


def _analyze_skill(
    text: str, skill: str, headings: List[Tuple[int, str]], catalog: Mapping[str, SkillDefinition],
    exclude_training_only: bool,
) -> SkillResult:
    definition = catalog.get(skill, SkillDefinition((skill,)))

    alias_hits = _find_hits(text, definition.aliases)
    flagged = [
        (hit, _context_flag(text, hit.start))
        for hit in alias_hits
        if not exclude_training_only or not _training_only(text, hit)
    ]

    clean = [_make_evidence(text, h, None, headings) for h, f in flagged if f is None]
    if clean:
        return SkillResult(skill, CONFIRMED, _distinct(clean), "")

    if flagged:
        evidence = _distinct([_make_evidence(text, h, f, headings) for h, f in flagged])
        flags = {f for _, f in flagged}
        reason = (
            _REASON_NEGATED if flags == {FLAG_NEGATED}
            else _REASON_HYPOTHETICAL if flags == {FLAG_HYPOTHETICAL}
            else _REASON_MIXED
        )
        return SkillResult(skill, UNCERTAIN, evidence, reason)

    # Related wording only counts when it is not itself negated or a learning goal
    # ("no experience with Docker" must not hint at skills that merely relate to Docker).
    related_hits = [
        hit for hit in _find_hits(text, definition.related)
        if _context_flag(text, hit.start) is None
    ]
    if related_hits:
        evidence = _distinct([_make_evidence(text, h, FLAG_RELATED, headings) for h in related_hits])
        terms = ", ".join(dict.fromkeys(e.matched_text for e in evidence))
        reason = (
            f"Only related wording was found ({terms}). That suggests the skill "
            "but does not by itself show it."
        )
        return SkillResult(skill, UNCERTAIN, evidence, reason)

    return SkillResult(skill, MISSING, (), _REASON_MISSING)


def analyze_skills(
    text: str, skills: Iterable[str], career: str = "", *,
    catalog: Mapping[str, SkillDefinition] | None = None,
    exclude_training_only: bool = False,
) -> AnalysisResult:
    """Classify each skill in ``skills`` against the resume ``text``.

    Skills missing from the catalog are matched on their own name only.
    """
    text = text or ""
    headings = _find_headings(text)
    definitions = SKILL_CATALOG if catalog is None else catalog
    results = tuple(
        _analyze_skill(text, skill, headings, definitions, exclude_training_only) for skill in dict.fromkeys(skills)
    )
    return AnalysisResult(career, results)


def analyze_resume(text: str, career: str) -> AnalysisResult:
    """Analyze ``text`` against the skills for a career path.

    Raises:
        ValueError: if ``career`` is not a known career path.
    """
    if career not in CAREER_SKILLS:
        raise ValueError(f"Unknown career path: {career!r}")
    return analyze_skills(text, CAREER_SKILLS[career], career)


def coverage_percent(counted_skills: int, total_skills: int) -> int:
    """Skill coverage = counted skills / target skills * 100, rounded half up.

    "Counted" means confirmed by the matcher plus any uncertain skills the
    user chose to confirm.  This is a coverage figure, not a hiring probability.
    """
    if total_skills <= 0:
        return 0
    return int(100 * counted_skills / total_skills + 0.5)