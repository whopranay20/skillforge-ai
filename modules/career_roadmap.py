"""Rule-based Career Roadmap engine for SkillForge AI (Stage 3).

Turns a skill analysis of the user's resume into a structured learning roadmap
for a chosen career path.  There is no Streamlit code here, and nothing is
logged, stored, or sent anywhere.

Responsibilities (kept separate on purpose)
-------------------------------------------
* ``modules/skill_analysis.py``  - finds skills in the resume text (reused here,
  never duplicated).
* ``modules/career_roadmap.py``  - THIS FILE: decides what to learn, in what order.
* ``pages/3_Career_Roadmap.py``  - displays the result and stores progress.

What is data and what is judgement
----------------------------------
Career paths, skill importance, prerequisites, learning plans and project ideas
below are *editorial content written by the project author*.  They are
reasonable starting points, not statistics learned from job data, and the UI
says so.  Edit them freely: the tests check the data is internally consistent.

Transparent rules
-----------------
1. Status of each required skill (from the resume analysis):
   have / verify (uncertain, not yet confirmed by the user) / missing.
2. Priority score = importance weight (core 3, important 2, supporting 1)
                    + 1 if it is a prerequisite of another unfinished skill.
   Score >= 3 -> High, 2 -> Medium, 1 -> Low.
3. Order = phase first, then higher score, then author order, always placing a
   prerequisite before the skills that depend on it.
4. No learning durations are given.  A real estimate would need data about
   learners that this project does not have.

Future AI integration
---------------------
``build_roadmap`` accepts any object implementing :class:`RoadmapGenerator`.
An AI-backed generator would receive the same structured inputs (the skill
analysis and the career path) and return the same :class:`Roadmap` objects, so
the UI would not need to change.  Only the rule-based generator exists today.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Dict, FrozenSet, Iterable, List, Optional, Protocol, Sequence, Tuple

from modules.skill_analysis import (
    CONFIRMED,
    MISSING,
    AnalysisResult,
    Evidence,
    analyze_skills,
    coverage_percent,
)

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
CORE = "core"
IMPORTANT = "important"
SUPPORTING = "supporting"
IMPORTANCE_WEIGHT = {CORE: 3, IMPORTANT: 2, SUPPORTING: 1}
IMPORTANCE_LABEL = {CORE: "Core skill", IMPORTANT: "Important skill", SUPPORTING: "Supporting skill"}
UNLOCK_BONUS = 1  # added when another unfinished skill depends on this one

PRIORITY_HIGH = "High"
PRIORITY_MEDIUM = "Medium"
PRIORITY_LOW = "Low"
HIGH_THRESHOLD = 3
MEDIUM_THRESHOLD = 2

STATUS_HAVE = "have"  # the resume analysis confirmed it
STATUS_USER_CONFIRMED = "user_confirmed"  # uncertain in the resume; the user confirmed it
STATUS_VERIFY = "verify"  # uncertain and not yet confirmed
STATUS_MISSING = "missing"

PHASE_TITLES = {1: "Foundation", 2: "Intermediate Skills", 3: "Advanced Skills", 4: "Career Readiness"}
PHASE_GOALS = {
    1: "Build the prerequisites everything else depends on. Finish these before moving on.",
    2: "Learn the role-specific tools and techniques, proving each one with a small practical exercise.",
    3: "Tackle advanced topics and real-world applications, and turn them into portfolio-quality work.",
    4: "Turn your skills into evidence employers can see, and prepare for interviews and applications.",
}

LEVEL_ORDER = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}
MAX_START_HERE = 3
MAX_LISTED_SKILLS_SHOWN = 6

_SKILLS_LIST_SECTIONS = frozenset({"skills", "technical skills", "core skills", "key skills"})


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class RoadmapError(ValueError):
    """Base class for roadmap input problems. ``str(error)`` is user-safe."""


class EmptyResumeError(RoadmapError):
    """There is no resume text to analyse."""


class UnknownCareerError(RoadmapError):
    """The requested career path does not exist."""


# --------------------------------------------------------------------------- #
# Static content types
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SkillPlan:
    """How to learn one skill. Shared by every career that needs the skill."""

    objective: str
    practical_task: str
    completion_criteria: Tuple[str, ...]
    activities: Tuple[str, ...]


@dataclass(frozen=True)
class CareerSkill:
    """How one skill matters for one specific career."""

    skill: str  # must be a key of SKILL_CATALOG and SKILL_PLANS
    phase: int  # 1, 2 or 3
    importance: str  # CORE, IMPORTANT or SUPPORTING
    reason: str  # why it matters for THIS career
    prerequisites: Tuple[str, ...] = ()  # other skills of the same career


@dataclass(frozen=True)
class ProjectIdea:
    id: str
    title: str
    level: str  # "Beginner", "Intermediate" or "Advanced"
    description: str
    skills: Tuple[str, ...]  # skills it demonstrates (subset of the career's skills)
    deliverables: Tuple[str, ...]


@dataclass(frozen=True)
class ReadinessTask:
    """A Phase 4 task (resume, portfolio, interview, applications)."""

    key: str
    group: str
    title: str
    detail: str

    @property
    def task_id(self) -> str:
        return f"ready:{self.key}"


@dataclass(frozen=True)
class CareerPath:
    name: str
    summary: str
    skills: Tuple[CareerSkill, ...]
    projects: Tuple[ProjectIdea, ...]
    interview_topics: Tuple[str, ...]


# --------------------------------------------------------------------------- #
# Result types
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class RoadmapItem:
    """One required skill, its standing in the resume, and how to learn it."""

    skill: str
    status: str
    phase: int
    importance: str
    priority: str
    priority_score: int
    reason: str  # why it has this priority
    objective: str
    practical_task: str
    activities: Tuple[str, ...]
    completion_criteria: Tuple[str, ...]
    prerequisites: Tuple[str, ...]
    blocked_by: Tuple[str, ...]  # unfinished prerequisites: do those first
    unlocks: Tuple[str, ...]  # unfinished skills that need this one
    evidence: Tuple[Evidence, ...]
    analysis_note: str  # the skill analyzer's explanation for uncertain/missing skills
    task_ids: Tuple[str, ...]  # one progress id per completion criterion

    @property
    def needs_work(self) -> bool:
        return self.status in (STATUS_VERIFY, STATUS_MISSING)

    @property
    def has_skill(self) -> bool:
        return self.status in (STATUS_HAVE, STATUS_USER_CONFIRMED)


@dataclass(frozen=True)
class PhasePlan:
    number: int
    title: str
    goal: str
    items: Tuple[RoadmapItem, ...] = ()  # phases 1-3: skills that need work
    readiness_tasks: Tuple[ReadinessTask, ...] = ()  # phase 4 only

    @property
    def task_ids(self) -> Tuple[str, ...]:
        ids = [tid for item in self.items for tid in item.task_ids]
        ids.extend(task.task_id for task in self.readiness_tasks)
        return tuple(ids)


@dataclass(frozen=True)
class ProjectRecommendation:
    project: ProjectIdea
    gap_skills: Tuple[str, ...]  # skills it would help you demonstrate that you still need
    owned_skills: Tuple[str, ...]  # skills you already have that it would showcase
    task_id: str


@dataclass(frozen=True)
class Roadmap:
    career: str
    summary: str
    generator: str
    items: Tuple[RoadmapItem, ...]  # every required skill, in the career's own order
    phases: Tuple[PhasePlan, ...]  # always four
    start_here: Tuple[RoadmapItem, ...]
    projects: Tuple[ProjectRecommendation, ...]
    coverage: int  # percent of required skills that are counted as present

    @property
    def total_skills(self) -> int:
        return len(self.items)

    @property
    def have_items(self) -> Tuple[RoadmapItem, ...]:
        return tuple(i for i in self.items if i.has_skill)

    @property
    def verify_items(self) -> Tuple[RoadmapItem, ...]:
        return tuple(i for i in self.items if i.status == STATUS_VERIFY)

    @property
    def missing_items(self) -> Tuple[RoadmapItem, ...]:
        return tuple(i for i in self.items if i.status == STATUS_MISSING)

    @property
    def needs_work_items(self) -> Tuple[RoadmapItem, ...]:
        return tuple(i for i in self.items if i.needs_work)

    @property
    def suggested_first_project(self) -> Optional[ProjectRecommendation]:
        return next((p for p in self.projects if p.gap_skills), None)

    @property
    def all_task_ids(self) -> FrozenSet[str]:
        ids = {tid for phase in self.phases for tid in phase.task_ids}
        ids.update(p.task_id for p in self.projects)
        return frozenset(ids)


@dataclass(frozen=True)
class PhaseProgress:
    phase: int
    done: int
    total: int

    @property
    def percent(self) -> Optional[int]:
        """None when the phase has no tasks (nothing to do)."""
        return coverage_percent(self.done, self.total) if self.total else None


@dataclass(frozen=True)
class ProgressSummary:
    phases: Tuple[PhaseProgress, ...]
    done: int
    total: int
    projects_done: int
    projects_total: int

    @property
    def percent(self) -> int:
        return coverage_percent(self.done, self.total)


# --------------------------------------------------------------------------- #
# Static content: learning plans (one per skill, shared by all careers)
# --------------------------------------------------------------------------- #
def _plan(
    objective: str, task: str, criteria: Sequence[str], activities: Sequence[str]
) -> SkillPlan:
    return SkillPlan(objective, task, tuple(criteria), tuple(activities))


SKILL_PLANS: Dict[str, SkillPlan] = {
    "Python": _plan(
        "Write small, readable Python programs using functions, loops, data structures and file handling.",
        "Build a command-line expense tracker that reads and writes a CSV file and prints a monthly summary.",
        [
            "I can write functions with parameters and return values without copying code.",
            "My program handles bad input (such as a non-number amount) without crashing.",
            "A README explains how to run the program.",
        ],
        [
            "Work through the official Python tutorial on docs.python.org up to modules and file input/output.",
            "Solve 15 to 20 beginner exercises (strings, lists, dictionaries) and review your own solutions a day later.",
        ],
    ),
    "SQL": _plan(
        "Query relational data with SELECT, WHERE, GROUP BY, JOIN and aggregate functions.",
        "Load a small sample database (SQLite needs no server) and write 10 queries that answer business "
        "questions, including at least 3 JOINs and 2 GROUP BY queries.",
        [
            "I can explain the difference between INNER JOIN and LEFT JOIN with an example.",
            "I saved 10 queries together with the question each one answers.",
            "I can filter and aggregate data without checking a reference for the basic syntax.",
        ],
        [
            "Practise in SQLite or a free online SQL playground.",
            "Read the official SQLite or PostgreSQL documentation on SELECT and JOIN.",
        ],
    ),
    "Machine Learning": _plan(
        "Train, evaluate and compare basic supervised models (regression and classification) on a tabular dataset.",
        "Using scikit-learn, build a classifier on a public dataset with a train/test split, compare two models, "
        "and write a short note on which is better and why.",
        [
            "I can explain overfitting and how a train/test split helps detect it.",
            "I compared at least two models on the same test set.",
            "My notebook or script runs top to bottom on a fresh machine.",
        ],
        [
            "Work through the supervised-learning sections of the scikit-learn user guide.",
            "Reproduce one end-to-end tutorial, then repeat it on a different dataset without the tutorial.",
        ],
    ),
    "Statistics": _plan(
        "Describe data and reason about uncertainty using distributions, mean, median, variance, correlation and basic hypothesis tests.",
        "Summarise a public dataset with descriptive statistics and run one hypothesis test (for example a t-test), "
        "explaining the result in plain language.",
        [
            "I can explain the difference between correlation and causation with an example.",
            "I can describe what a p-value means, and what it does not mean, in my own words.",
            "My analysis states its assumptions and limits.",
        ],
        [
            "Study an introductory statistics resource covering descriptive statistics and probability.",
            "Compute mean, variance and correlation by hand for a small dataset, then check with Python or Excel.",
        ],
    ),
    "Pandas": _plan(
        "Load, filter, group, merge and reshape tabular data with pandas.",
        "Analyse a public CSV dataset: clean column names, handle missing values, group and aggregate, "
        "and export a tidy summary table.",
        [
            "I can use groupby and merge without copying code.",
            "I handled missing values deliberately and documented how.",
            "My analysis is a script or notebook that someone else can re-run.",
        ],
        [
            "Work through the official pandas getting-started tutorials.",
            "Redo an analysis you once did in Excel using pandas and compare the results.",
        ],
    ),
    "NumPy": _plan(
        "Use arrays, vectorised operations, indexing and broadcasting instead of Python loops.",
        "Re-implement a small calculation (for example normalising a dataset or computing distances between points) "
        "with NumPy arrays and compare it with a loop version.",
        [
            "I can explain broadcasting with an example.",
            "I replaced at least one loop with a vectorised operation.",
            "I can reshape and slice arrays correctly.",
        ],
        [
            "Read the NumPy absolute-basics-for-beginners guide in the official documentation.",
            "Practise indexing and slicing 2D arrays with 10 small exercises.",
        ],
    ),
    "Data Visualization": _plan(
        "Choose an appropriate chart type and produce clear, labelled visualisations.",
        "Create a one-page report with 4 charts that answer specific questions about a dataset, each with a title, "
        "labelled axes and a one-sentence takeaway.",
        [
            "Every chart has a title, axis labels and a stated takeaway.",
            "I can justify why I chose each chart type.",
            "I avoided misleading axes and unnecessary decoration.",
        ],
        [
            "Learn one tool well (Matplotlib, Plotly, Tableau Public or Power BI).",
            "Critique three charts from published reports: what works and what misleads?",
        ],
    ),
    "Linux": _plan(
        "Work confidently on the Linux command line: files, permissions, processes and package management.",
        "Set up a Linux environment (a virtual machine or Windows Subsystem for Linux) and complete a checklist: "
        "navigate the file system, change permissions, search logs with grep, and write one shell script.",
        [
            "I can explain file permissions (such as chmod 640) and apply them correctly.",
            "I can search and filter a log file with grep, less and tail.",
            "I wrote and ran a shell script that automates a repeated task.",
        ],
        [
            "Install WSL or a Linux virtual machine and use it for your coursework for a week.",
            "Follow a guided command-line tutorial and note every new command in your own cheat sheet.",
        ],
    ),
    "Networking": _plan(
        "Explain how data moves across networks: the TCP/IP model, IP addressing, DNS, HTTP and common ports.",
        "Capture traffic from your own computer with Wireshark while loading a web page, then identify the DNS lookup, "
        "the TCP handshake and the HTTP request, and write what each shows. Only capture networks you own or have permission to monitor.",
        [
            "I can explain the TCP three-way handshake.",
            "I can subnet a simple IPv4 network by hand.",
            "I can identify DNS, TCP and HTTP packets in a capture of my own traffic.",
        ],
        [
            "Study a networking-fundamentals resource covering the TCP/IP model, IP addressing and DNS.",
            "Practise subnetting with 10 worked examples.",
        ],
    ),
    "Cybersecurity": _plan(
        "Understand core security concepts: the CIA triad, common threats, authentication, least privilege and basic risk management.",
        "Write a two-page threat assessment of a simple system you know (such as a home network or small web app): "
        "assets, threats, existing controls and recommended improvements.",
        [
            "I can explain confidentiality, integrity and availability with examples.",
            "My assessment names assets, threats and a control for each.",
            "I can distinguish a vulnerability, a threat and a risk.",
        ],
        [
            "Use a public certification exam outline (for example CompTIA Security+) as a syllabus for self-study.",
            "Read two public incident write-ups and note which control would have helped.",
        ],
    ),
    "Ethical Hacking": _plan(
        "Perform authorised, legal security testing methodically: reconnaissance, scanning, exploitation basics and reporting.",
        "In a deliberately vulnerable practice lab that you own or are explicitly permitted to use, find and document "
        "three vulnerabilities, each with reproduction steps and a recommended fix.",
        [
            "I only test systems I own or have written permission to test.",
            "My write-up gives reproduction steps, impact and a fix for each finding.",
            "I can explain what each tool I used actually does.",
        ],
        [
            "Use intentionally vulnerable practice labs and beginner capture-the-flag (CTF) challenges.",
            "Read the legal and ethical guidelines for security testing in your country before practising.",
        ],
    ),
    "Incident Response": _plan(
        "Describe and follow an incident response lifecycle: preparation, detection, containment, eradication, recovery and lessons learned.",
        "Take a published sample incident scenario or a sample log set and write an incident report with a timeline, "
        "indicators of compromise, containment steps and lessons learned.",
        [
            "I can list the phases of the incident response lifecycle and what happens in each.",
            "My report has a timeline, a scope and recommended actions.",
            "I can explain how I would preserve evidence.",
        ],
        [
            "Read a public incident-handling guide (for example NIST incident handling guidance).",
            "Practise with sample log data: find the first sign of compromise and explain how you spotted it.",
        ],
    ),
    "JavaScript": _plan(
        "Write JavaScript that manipulates the DOM, handles events and fetches data asynchronously.",
        "Build an interactive to-do or quiz page in plain JavaScript that keeps its data in the browser and fetches "
        "one piece of data from a public API.",
        [
            "I can explain promises and async/await and use fetch correctly.",
            "The page shows a visible message when the API request fails.",
            "I can debug with the browser developer tools.",
        ],
        [
            "Work through the JavaScript guide on MDN Web Docs.",
            "Rebuild one small page feature (such as a form validator) from scratch without a tutorial.",
        ],
    ),
    "Git": _plan(
        "Use Git for daily work: commits, branches, merges and pushing to a remote repository such as GitHub.",
        "Create a repository for one of your projects with at least 10 meaningful commits, a feature branch merged "
        "through a pull request, and a clear README.",
        [
            "My commit messages say what changed and why.",
            "I can resolve a simple merge conflict.",
            "My repository has a README and a .gitignore file.",
        ],
        [
            "Read the basics and branching chapters of the free Pro Git book.",
            "Practise branching and merging in a throwaway repository.",
        ],
    ),
    "Data Structures": _plan(
        "Choose and implement core data structures (lists, stacks, queues, hash maps, trees) and know their trade-offs.",
        "Implement a stack, a queue and a hash map from scratch in your main language, each with tests, and note the "
        "time complexity of every operation.",
        [
            "I can state the time complexity of common operations on each structure.",
            "My implementations have passing tests.",
            "I can pick the right structure for a given problem and justify the choice.",
        ],
        [
            "Study each structure, then implement it without looking at a reference.",
            "Solve 10 easy problems that each need a specific structure.",
        ],
    ),
    "Algorithms": _plan(
        "Apply searching, sorting, recursion and basic dynamic programming, and analyse their time complexity.",
        "Implement binary search, merge sort and a recursive solution with memoisation, then compare running times "
        "for different input sizes.",
        [
            "I can explain Big-O for my solutions.",
            "I solved problems on each topic without seeing the solution first.",
            "I measured and compared runtimes for different input sizes.",
        ],
        [
            "Practise on an online problem-solving platform, starting with easy problems.",
            "After every solution, write down its time and space complexity.",
        ],
    ),
    "APIs": _plan(
        "Consume and design REST APIs: HTTP methods, status codes, JSON and authentication basics.",
        "Build a small REST API (for example a notes service) with endpoints to create, read, update and delete items, "
        "and test it with a client tool or automated tests.",
        [
            "I can explain GET, POST, PUT and DELETE and use sensible status codes.",
            "My API validates input and returns helpful error messages.",
            "I documented each endpoint with an example request.",
        ],
        [
            "Call a public API from code and practise handling errors and rate limits.",
            "Read the documentation of a REST API you like and note how it is structured.",
        ],
    ),
    "Excel": _plan(
        "Organise and analyse data in spreadsheets with formulas, lookups, pivot tables and charts.",
        "Take a messy sales dataset, clean it, and build a workbook with a pivot-table summary, a lookup formula and two charts.",
        [
            "I can use a lookup function (XLOOKUP or VLOOKUP) and explain when it fails.",
            "I can build and refresh a pivot table.",
            "My workbook keeps raw data separate from calculations.",
        ],
        [
            "Work through a spreadsheet tutorial covering formulas, pivot tables and charts.",
            "Recreate a report you have seen using only a raw-data sheet.",
        ],
    ),
    "Data Cleaning": _plan(
        "Detect and fix missing values, duplicates, inconsistent formats and outliers, and document each decision.",
        "Choose a messy public dataset, list every data-quality problem you find, fix them, and write a short log of "
        "what changed and why.",
        [
            "I produced a before-and-after summary of row counts and missing values.",
            "Every cleaning step is documented and repeatable.",
            "I can justify why I dropped or filled missing values.",
        ],
        [
            "Practise on a dataset with known problems and write your own data-quality checklist.",
            "Compare two ways of handling missing values and note the effect on the results.",
        ],
    ),
    "Deep Learning": _plan(
        "Train a small neural network and understand layers, activation functions, loss and optimisation.",
        "Train a simple image or text classifier with a deep-learning framework (such as PyTorch or Keras), plot "
        "training and validation loss, and explain what you see.",
        [
            "I can explain what a loss function and an optimiser do.",
            "I plotted training and validation curves and spotted overfitting.",
            "I can explain why I chose my network architecture.",
        ],
        [
            "Work through an introductory deep-learning tutorial in one framework.",
            "Change one hyper-parameter at a time and record the effect.",
        ],
    ),
    "Model Evaluation": _plan(
        "Evaluate models properly: metrics, cross-validation, baselines and error analysis.",
        "For a classifier you built, report accuracy, precision, recall and F1, compare against a simple baseline, run "
        "cross-validation, and write an error analysis of 10 misclassified examples.",
        [
            "I can explain when accuracy is a misleading metric.",
            "I compared my model with a simple baseline.",
            "I analysed concrete failure cases.",
        ],
        [
            "Read the model-evaluation section of the scikit-learn user guide.",
            "Repeat an evaluation on an imbalanced dataset and note how the metrics differ.",
        ],
    ),
    "Model Deployment": _plan(
        "Package a trained model and serve predictions through an API or app, with a reproducible environment.",
        "Wrap a trained model in a small web API or app, add input validation, document how to run it, and containerise "
        "it if you know Docker.",
        [
            "Someone else can run my model service from the README alone.",
            "The service validates input and handles errors.",
            "The model file and code versions are recorded.",
        ],
        [
            "Serve a model with a lightweight web framework.",
            "Write a short note on what could go wrong in production (bad inputs, data drift).",
        ],
    ),
    "Docker": _plan(
        "Containerise an application so it runs the same way everywhere.",
        "Write a Dockerfile for one of your projects, build the image, run the container, and document the commands in the README.",
        [
            "I can explain the difference between an image and a container.",
            "My container builds and runs from a clean checkout.",
            "I used a .dockerignore file and did not put secrets in the image.",
        ],
        [
            "Follow the official Docker getting-started guide.",
            "Containerise a project you already have.",
        ],
    ),
    "HTML & CSS": _plan(
        "Build accessible, responsive pages using semantic HTML and modern CSS (flexbox and grid).",
        "Recreate a simple landing page from a design you like using semantic HTML and CSS only, and make it responsive "
        "down to phone width.",
        [
            "My page uses semantic elements (header, main, nav, footer).",
            "The layout works at phone and desktop widths.",
            "Text has enough colour contrast and images have alt text.",
        ],
        [
            "Work through the HTML and CSS learning material on MDN Web Docs.",
            "Check your page with the browser's accessibility tools.",
        ],
    ),
    "React": _plan(
        "Build component-based interfaces with state, props and effects.",
        "Build a small multi-component app (such as a notes or movie-search app) that fetches data, manages state and "
        "handles loading and error states.",
        [
            "I can explain props versus state and when a component re-renders.",
            "My app shows loading and error states.",
            "I split the interface into reusable components.",
        ],
        [
            "Work through the official React learning guide.",
            "Rebuild one of your plain-JavaScript projects in React.",
        ],
    ),
    "Backend Development": _plan(
        "Build server-side applications with routing, validation, persistence and authentication basics.",
        "Build a web service with a framework you choose (Flask, Django, FastAPI or Express) that stores data in a "
        "database and has input validation and error handling.",
        [
            "My app stores data in a database and validates every input.",
            "Secrets are kept out of the source code.",
            "I can explain the request and response cycle of my framework.",
        ],
        [
            "Follow the official tutorial for one backend framework from start to finish.",
            "Add a feature (such as login) without following a tutorial.",
        ],
    ),
    "Testing": _plan(
        "Write automated tests that catch regressions: unit tests, edge cases and simple integration tests.",
        "Add a test suite to one of your projects: at least 10 tests covering normal cases, edge cases and invalid "
        "input, runnable with a single command.",
        [
            "My tests run with one command and pass.",
            "I tested at least three edge cases or error paths.",
            "I can explain the difference between unit and integration tests.",
        ],
        [
            "Learn pytest (or your language's standard test tool) from its official documentation.",
            "Fix a bug by first writing a failing test that reproduces it.",
        ],
    ),
    "Object-Oriented Programming": _plan(
        "Model problems with classes, encapsulation, inheritance or composition, and polymorphism.",
        "Design and implement a small library or inventory system with at least three related classes, and write a "
        "short note on where you chose composition over inheritance.",
        [
            "I can explain encapsulation, inheritance and polymorphism with my own examples.",
            "Each of my classes has one clear responsibility.",
            "I can justify one place where I chose composition over inheritance.",
        ],
        [
            "Study the object-oriented chapters of your language's official tutorial.",
            "Refactor one of your scripts into classes and compare the readability.",
        ],
    ),
    "Cryptography": _plan(
        "Explain core cryptographic building blocks: hashing, symmetric and public-key encryption, digital signatures and TLS.",
        "Write a short demo that hashes passwords safely (salted, with a slow hash) and encrypts and decrypts a message "
        "with a well-known library, and explain why you should never invent your own cipher.",
        [
            "I can explain hashing versus encryption versus signing.",
            "I can explain why passwords need salting and a slow hash.",
            "I used a vetted library, not home-made cryptography.",
        ],
        [
            "Study an introductory cryptography resource.",
            "Inspect the TLS certificate of a website and describe each field.",
        ],
    ),
    "Web Security": _plan(
        "Recognise and prevent common web vulnerabilities such as injection, cross-site scripting and broken authentication.",
        "In a local, intentionally vulnerable practice app, reproduce an SQL injection and a cross-site scripting issue, "
        "then fix each in code and explain the fix.",
        [
            "I can describe the OWASP Top 10 categories at a high level.",
            "I demonstrated and then fixed one injection issue and one XSS issue.",
            "I can explain why input validation alone is not enough.",
        ],
        [
            "Work through the OWASP Top 10 documentation.",
            "Practise in a deliberately vulnerable app that you run on your own machine.",
        ],
    ),
    "Security Monitoring": _plan(
        "Collect, search and interpret logs to detect suspicious activity.",
        "Using sample logs or a free log-analysis tool in a lab, write three detection rules or queries (for example "
        "repeated failed logins) and explain the false-positive risk of each.",
        [
            "I can read a log entry and identify who, what, when and where.",
            "My queries find the suspicious events planted in the sample data.",
            "I noted the false-positive risk of each rule.",
        ],
        [
            "Set up a small log-analysis lab with a free tool and sample data.",
            "Study how a security operations centre triages alerts.",
        ],
    ),
}


# --------------------------------------------------------------------------- #
# Static content: career paths
# --------------------------------------------------------------------------- #
def _req(
    skill: str, phase: int, importance: str, reason: str, prerequisites: Sequence[str] = ()
) -> CareerSkill:
    return CareerSkill(skill, phase, importance, reason, tuple(prerequisites))


def _project(
    pid: str, title: str, level: str, description: str,
    skills: Sequence[str], deliverables: Sequence[str],
) -> ProjectIdea:
    return ProjectIdea(pid, title, level, description, tuple(skills), tuple(deliverables))


CAREER_PATHS: Dict[str, CareerPath] = {
    "Data Analyst": CareerPath(
        name="Data Analyst",
        summary="Turns raw data into clear answers for business questions using spreadsheets, SQL and visualisation.",
        skills=(
            _req("Excel", 1, CORE, "Spreadsheets are the everyday tool for quick analysis and reporting in most analyst roles."),
            _req("SQL", 1, CORE, "Most business data lives in databases, and analysts are expected to query it directly."),
            _req("Statistics", 1, IMPORTANT, "Sound conclusions need descriptive statistics and an understanding of variation and sampling."),
            _req("Python", 2, IMPORTANT, "Scripting automates repeated analysis and handles data that is too large for spreadsheets."),
            _req("Pandas", 2, IMPORTANT, "Pandas is the standard Python tool for cleaning and summarising tabular data.", ("Python",)),
            _req("Data Cleaning", 2, CORE, "Real datasets are messy, and analysts spend much of their time making data trustworthy."),
            _req("Data Visualization", 2, CORE, "Findings only matter if stakeholders can understand them quickly and accurately."),
            _req("Git", 3, SUPPORTING, "Version control and a public portfolio make your analysis reproducible and visible."),
            _req("Machine Learning", 3, SUPPORTING, "Basic predictive modelling is a useful extra but is not required for most analyst roles.", ("Python", "Statistics")),
        ),
        projects=(
            _project("da-sales-workbook", "Sales Performance Workbook", "Beginner",
                     "Clean a messy sales dataset in a spreadsheet and build a pivot-table report with charts.",
                     ("Excel", "Data Cleaning", "Data Visualization"),
                     ("Cleaned workbook", "Pivot-table summaries", "One-page findings")),
            _project("da-sql-questions", "SQL Business Questions", "Intermediate",
                     "Answer ten business questions from a sample database using JOIN and GROUP BY queries.",
                     ("SQL", "Statistics"),
                     ("Query file with each question", "Short write-up of the answers")),
            _project("da-end-to-end", "End-to-End Public Dataset Analysis", "Advanced",
                     "Analyse a public dataset with Python, visualise the results, and write a recommendation with its limits.",
                     ("Python", "Pandas", "Data Cleaning", "Data Visualization", "Statistics", "Git"),
                     ("Repository with a re-runnable notebook", "README with findings and limitations")),
        ),
        interview_topics=(
            "Write a query using JOIN and GROUP BY and explain what it returns.",
            "Walk through one analysis from business question to recommendation.",
            "Interpret a chart or summary statistic and state its limits.",
        ),
    ),
    "Data Scientist": CareerPath(
        name="Data Scientist",
        summary="Builds statistical and machine-learning models to answer questions and make predictions from data.",
        skills=(
            _req("Python", 1, CORE, "Python and its ecosystem are the main tools of modern data science."),
            _req("Statistics", 1, CORE, "Modelling and experiment design rest on probability and statistical inference."),
            _req("SQL", 1, IMPORTANT, "You need to pull your own data from databases."),
            _req("NumPy", 2, IMPORTANT, "Numerical arrays underpin pandas, scikit-learn and most scientific Python.", ("Python",)),
            _req("Pandas", 2, CORE, "Pandas is the standard tool for preparing and exploring tabular data.", ("Python",)),
            _req("Data Cleaning", 2, IMPORTANT, "Model quality is limited by data quality."),
            _req("Data Visualization", 2, IMPORTANT, "Exploratory plots reveal problems and communicate results."),
            _req("Machine Learning", 2, CORE, "Training and comparing models is the heart of the role.", ("Python", "Statistics")),
            _req("Model Evaluation", 3, CORE, "A model is only useful if you can measure and trust its performance.", ("Machine Learning",)),
            _req("Deep Learning", 3, SUPPORTING, "Needed for image, text and other unstructured-data problems, but not for every data-science role.", ("Machine Learning",)),
            _req("Git", 3, SUPPORTING, "Reproducible, shareable work is expected on data teams."),
        ),
        projects=(
            _project("ds-eda", "Exploratory Analysis Notebook", "Beginner",
                     "Explore a public dataset: summarise it, visualise it, and test one simple hypothesis.",
                     ("Python", "Pandas", "Data Visualization", "Statistics"),
                     ("Notebook with clear sections", "Written conclusions with caveats")),
            _project("ds-predictive", "Predictive Model with Honest Evaluation", "Intermediate",
                     "Clean a dataset, train two models, and evaluate them against a simple baseline.",
                     ("Python", "Pandas", "Data Cleaning", "Machine Learning", "Model Evaluation"),
                     ("Notebook or script that re-runs", "Evaluation table with a baseline", "Error analysis")),
            _project("ds-deep", "Deep Learning Mini-Project", "Advanced",
                     "Train a small neural network on an image or text task and analyse where it fails.",
                     ("Deep Learning", "Model Evaluation", "Python", "Git"),
                     ("Repository with training code", "Training and validation curves", "README with limitations")),
        ),
        interview_topics=(
            "Explain overfitting and how you would detect and reduce it.",
            "Describe how you would evaluate a classifier on imbalanced data.",
            "Walk through one end-to-end modelling project, including the mistakes you made.",
        ),
    ),
    "Machine Learning Engineer": CareerPath(
        name="Machine Learning Engineer",
        summary="Builds, deploys and maintains machine-learning systems that run reliably in production.",
        skills=(
            _req("Python", 1, CORE, "Python is the main language for building and serving machine-learning systems."),
            _req("Git", 1, IMPORTANT, "Engineering teams collaborate through version control."),
            _req("Data Structures", 1, IMPORTANT, "Production code and technical interviews both rely on solid fundamentals."),
            _req("Algorithms", 2, IMPORTANT, "Choosing efficient approaches matters at scale.", ("Data Structures",)),
            _req("Statistics", 2, IMPORTANT, "Understanding the mathematics behind models helps you avoid misusing them."),
            _req("NumPy", 2, IMPORTANT, "Numerical arrays underpin almost every machine-learning library.", ("Python",)),
            _req("Pandas", 2, IMPORTANT, "Data preparation is a large part of any machine-learning pipeline.", ("Python",)),
            _req("Machine Learning", 2, CORE, "The core modelling skill for the role.", ("Python", "Statistics")),
            _req("Model Evaluation", 2, CORE, "You must prove a model works before shipping it.", ("Machine Learning",)),
            _req("Deep Learning", 3, IMPORTANT, "Many production systems use neural networks for vision and language tasks.", ("Machine Learning",)),
            _req("APIs", 3, IMPORTANT, "Models are usually consumed by other systems through APIs.", ("Python",)),
            _req("Docker", 3, IMPORTANT, "Containers make models reproducible and portable."),
            _req("Model Deployment", 3, CORE, "Deployment is what separates an ML engineer from a modeller.", ("Machine Learning", "APIs")),
        ),
        projects=(
            _project("mle-algos", "Algorithms Practice Repository", "Beginner",
                     "Implement core data structures and algorithms in Python with tests and complexity notes.",
                     ("Python", "Data Structures", "Algorithms", "Git"),
                     ("Repository with tests", "Complexity notes in the README")),
            _project("mle-model", "Trained Model with Evaluation Report", "Intermediate",
                     "Prepare data with pandas, train a model, and write an evaluation report against a baseline.",
                     ("Python", "NumPy", "Pandas", "Machine Learning", "Model Evaluation"),
                     ("Re-runnable training script", "Evaluation report")),
            _project("mle-service", "Model Served as a Containerised API", "Advanced",
                     "Serve a trained model behind a validated API and package it in a Docker container.",
                     ("Model Deployment", "APIs", "Docker", "Machine Learning", "Git"),
                     ("API with input validation", "Dockerfile", "README with run instructions")),
        ),
        interview_topics=(
            "Explain how you would take a trained model to production and monitor it.",
            "Solve a data-structures or algorithms problem and state its complexity.",
            "Describe how you would make a model service reproducible.",
        ),
    ),
    "Python Developer": CareerPath(
        name="Python Developer",
        summary="Builds reliable software, services and tools in Python.",
        skills=(
            _req("Python", 1, CORE, "The core language of the role."),
            _req("Git", 1, CORE, "Every professional team uses version control."),
            _req("Object-Oriented Programming", 1, IMPORTANT, "Larger Python programs are organised around classes and well-defined responsibilities.", ("Python",)),
            _req("Data Structures", 2, IMPORTANT, "Choosing the right structure keeps code simple and fast."),
            _req("Algorithms", 2, SUPPORTING, "Useful for performance work and common in technical interviews.", ("Data Structures",)),
            _req("SQL", 2, IMPORTANT, "Most applications store their data in a relational database."),
            _req("APIs", 2, CORE, "Python services are usually built and consumed through APIs.", ("Python",)),
            _req("Backend Development", 2, CORE, "Frameworks such as Flask, Django and FastAPI are the day-to-day tools of Python web work.", ("Python",)),
            _req("Testing", 3, IMPORTANT, "Automated tests are expected in professional code.", ("Python",)),
            _req("Docker", 3, SUPPORTING, "Containers make applications easy to run and deploy."),
            _req("Linux", 3, SUPPORTING, "Most servers run Linux, so command-line skills help with deployment and debugging."),
        ),
        projects=(
            _project("py-cli", "Command-Line Tool with Tests", "Beginner",
                     "Build a command-line utility with classes and automated tests, hosted in a Git repository.",
                     ("Python", "Object-Oriented Programming", "Testing", "Git"),
                     ("Repository with a README", "Test suite that runs with one command")),
            _project("py-api", "REST API with a Database", "Intermediate",
                     "Build a small REST API that stores data in a database and validates every request.",
                     ("APIs", "Backend Development", "SQL", "Python", "Testing"),
                     ("Documented endpoints", "Database schema", "Automated tests")),
            _project("py-deploy", "Deployed Service in a Container", "Advanced",
                     "Package a web service in a Docker container and run it on a Linux machine or virtual machine.",
                     ("Backend Development", "Docker", "Linux", "Testing", "Git", "APIs"),
                     ("Dockerfile", "Deployment notes", "Test results")),
        ),
        interview_topics=(
            "Explain how Python handles mutability, objects and its built-in data structures.",
            "Design a small REST API and discuss validation, errors and testing.",
            "Solve an algorithm problem and state its complexity.",
        ),
    ),
    "Full Stack Developer": CareerPath(
        name="Full Stack Developer",
        summary="Builds both the user-facing and the server-side parts of web applications.",
        skills=(
            _req("HTML & CSS", 1, CORE, "Every web interface is built on HTML structure and CSS styling."),
            _req("JavaScript", 1, CORE, "JavaScript is the language of the browser."),
            _req("Git", 1, IMPORTANT, "Teams collaborate on code through version control."),
            _req("React", 2, CORE, "Component-based front-end libraries such as React are widely used for modern interfaces.", ("JavaScript", "HTML & CSS")),
            _req("Backend Development", 2, CORE, "The server side stores data, enforces rules and exposes APIs."),
            _req("APIs", 2, CORE, "The front end and back end communicate through APIs."),
            _req("SQL", 2, IMPORTANT, "Most web applications keep their data in a relational database."),
            _req("Web Security", 3, IMPORTANT, "Every web application you ship is a target, so secure defaults are part of the job."),
            _req("Testing", 3, IMPORTANT, "Automated tests let you change code without breaking it."),
            _req("Docker", 3, SUPPORTING, "Containers make applications easy to run and deploy."),
        ),
        projects=(
            _project("fs-portfolio", "Responsive Portfolio Page", "Beginner",
                     "Build and publish a responsive, accessible personal page with HTML, CSS and a little JavaScript.",
                     ("HTML & CSS", "JavaScript", "Git"),
                     ("Live or locally runnable page", "Repository with a README")),
            _project("fs-react", "React Front End with an API", "Intermediate",
                     "Build a React front end that loads and updates data from an API, with loading and error states.",
                     ("React", "JavaScript", "APIs", "HTML & CSS"),
                     ("Working front end", "Notes on state management")),
            _project("fs-fullstack", "Full-Stack App with Login and Tests", "Advanced",
                     "Build a full-stack app with a database, user login, input validation and automated tests.",
                     ("React", "Backend Development", "SQL", "Web Security", "Testing", "Docker", "Git", "APIs"),
                     ("Repository with a README", "Security notes", "Automated tests")),
        ),
        interview_topics=(
            "Explain what happens between typing a web address and seeing a page.",
            "Discuss how you would secure a login flow.",
            "Walk through the architecture of one app you built, from database to user interface.",
        ),
    ),
    "Cybersecurity Analyst": CareerPath(
        name="Cybersecurity Analyst",
        summary="Monitors systems for threats, investigates alerts and helps organisations respond to security incidents.",
        skills=(
            _req("Networking", 1, CORE, "You cannot defend or investigate what you do not understand: traffic, protocols and addressing come first."),
            _req("Linux", 1, CORE, "Most servers and many security tools run on Linux."),
            _req("Cybersecurity", 1, CORE, "The core vocabulary and concepts that every other security skill builds on."),
            _req("Python", 2, IMPORTANT, "Automation and log parsing save analysts hours of manual work."),
            _req("Cryptography", 2, IMPORTANT, "Assessing controls requires understanding encryption, hashing and certificates."),
            _req("Web Security", 2, IMPORTANT, "Many real incidents involve web applications."),
            _req("Security Monitoring", 2, CORE, "Detecting suspicious activity from logs and alerts is the core day-to-day analyst task.", ("Networking", "Linux")),
            _req("Incident Response", 3, CORE, "Responding to an incident in a structured way is a defining analyst skill.", ("Security Monitoring",)),
            _req("Ethical Hacking", 3, IMPORTANT, "Understanding how attackers work improves detection and defence.", ("Networking", "Linux")),
            _req("SQL", 3, SUPPORTING, "Log investigations often need SQL, and it helps you understand injection attacks."),
        ),
        projects=(
            _project("cy-network", "Home Network Map and Traffic Study", "Beginner",
                     "Map a network you own and study its traffic to explain how DNS, TCP and HTTP behave.",
                     ("Networking", "Linux", "Cybersecurity"),
                     ("Network diagram", "Annotated traffic capture notes")),
            _project("cy-logs", "Log Analysis Detection Lab", "Intermediate",
                     "Write detection queries or rules against sample logs and document their false-positive risk.",
                     ("Security Monitoring", "Linux", "Python", "SQL"),
                     ("Detection rules", "Short write-up of findings")),
            _project("cy-report", "Vulnerability Assessment and Incident Report", "Advanced",
                     "Assess a deliberately vulnerable lab you are permitted to test, then write an incident-style report.",
                     ("Ethical Hacking", "Web Security", "Incident Response", "Cryptography"),
                     ("Findings with reproduction steps", "Incident-style report with a timeline")),
        ),
        interview_topics=(
            "Walk through how you would triage a suspicious login alert.",
            "Explain the TCP handshake and DNS lookups, and how attackers abuse them.",
            "Describe the incident response lifecycle using an example.",
        ),
    ),
}


# Phase 4 tasks that apply to every career. Career-specific interview topics and
# personalised resume tasks are added in _readiness_tasks().
GENERIC_READINESS: Tuple[ReadinessTask, ...] = (
    ReadinessTask("projects-section", "Resume improvements", "Add or tidy a Projects section",
                  "List 2 to 3 projects, each with the skills it demonstrates, what you built, and a measurable result or link."),
    ReadinessTask("skills-in-context", "Resume improvements", "Show skills in context, not just in a list",
                  "For each key skill, include at least one project or experience bullet that shows how you used it."),
    ReadinessTask("proofread", "Resume improvements", "Proofread and format your resume",
                  "Check spelling, consistent dates and clear headings, and make sure the text in your PDF can be selected and copied."),
    ReadinessTask("github-projects", "GitHub and portfolio", "Publish your best projects on GitHub",
                  "Give each repository a README covering the problem, your approach, how to run it, the results and the limitations."),
    ReadinessTask("portfolio-page", "GitHub and portfolio", "Create a simple portfolio page or profile README",
                  "Link your 2 to 3 strongest projects, your resume and a way to contact you."),
    ReadinessTask("intro-pitch", "Interview preparation", "Prepare a 60-second introduction",
                  "Cover who you are, what you have built and the role you are aiming for."),
    ReadinessTask("project-stories", "Interview preparation", "Prepare two project stories",
                  "For each one: the problem, what you did, a challenge you solved and what you would do differently."),
    ReadinessTask("read-postings", "Job applications", "Study real job postings for this role",
                  "Read five postings and note the skills that appear in most of them. Compare them with this roadmap and adjust your plan."),
    ReadinessTask("tailor-and-track", "Job applications", "Tailor each application and track it",
                  "Match your resume wording to each posting honestly, and keep a simple log of where and when you applied."),
)


# --------------------------------------------------------------------------- #
# Lookups and validation
# --------------------------------------------------------------------------- #
def list_careers() -> Tuple[str, ...]:
    """Names of the supported career paths, in display order."""
    return tuple(CAREER_PATHS)


def get_career_path(name: str) -> CareerPath:
    """Return the career path called ``name``.

    Raises:
        UnknownCareerError: if there is no such career path.
    """
    if not isinstance(name, str) or name not in CAREER_PATHS:
        raise UnknownCareerError(
            f"Unknown career path: {name!r}. Choose one of: {', '.join(CAREER_PATHS)}."
        )
    return CAREER_PATHS[name]


# --------------------------------------------------------------------------- #
# Generator interface and the rule-based implementation
# --------------------------------------------------------------------------- #
class RoadmapGenerator(Protocol):
    """Anything that can turn a skill analysis into a :class:`Roadmap`.

    Implement this to plug in a different engine (for example one backed by a
    language model).  It receives the structured skill analysis, which includes
    short evidence snippets (single resume lines), but never the full resume text.
    If a future generator sends data to an external service, the UI must tell
    the user first: that is a privacy decision, not an implementation detail.
    """

    name: str

    def generate(
        self, analysis: AnalysisResult, path: CareerPath, confirmed_skills: FrozenSet[str]
    ) -> "Roadmap":
        ...


def _priority_for(score: int) -> str:
    if score >= HIGH_THRESHOLD:
        return PRIORITY_HIGH
    if score >= MEDIUM_THRESHOLD:
        return PRIORITY_MEDIUM
    return PRIORITY_LOW


def _priority_reason(career_skill: CareerSkill, unlocks: Tuple[str, ...], status: str) -> str:
    parts = [f"{IMPORTANCE_LABEL[career_skill.importance]} for this role. {career_skill.reason}"]
    if unlocks:
        parts.append(f"It is also a prerequisite for: {', '.join(unlocks)}.")
    if status == STATUS_VERIFY:
        parts.append(
            "Your resume only mentions it indirectly or in a negative or learning context, "
            "so confirm whether you can demonstrate it."
        )
    return " ".join(parts)


def _order_unfinished(items: List[RoadmapItem], author_index: Dict[str, int]) -> List[RoadmapItem]:
    """Order by phase, then score, then author order, prerequisites always first."""
    pending = list(items)
    names = {item.skill for item in pending}
    placed: set = set()
    ordered: List[RoadmapItem] = []
    while pending:
        ready = [i for i in pending if all(p in placed or p not in names for p in i.prerequisites)]
        if not ready:  # defensive: a cycle in the data; fall back to plain ordering
            ready = pending
        chosen = min(ready, key=lambda i: (i.phase, -i.priority_score, author_index[i.skill]))
        ordered.append(chosen)
        placed.add(chosen.skill)
        pending.remove(chosen)
    return ordered


def _is_skills_list_section(section: Optional[str]) -> bool:
    return section is not None and section.lower() in _SKILLS_LIST_SECTIONS


def _is_project_section(section: Optional[str]) -> bool:
    return section is not None and "project" in section.lower()


def _readiness_tasks(path: CareerPath, items: Sequence[RoadmapItem]) -> Tuple[ReadinessTask, ...]:
    """Phase 4 tasks: personalised resume advice first, then the standard set."""
    personalised: List[ReadinessTask] = []

    for item in items:
        if item.status == STATUS_VERIFY:
            personalised.append(ReadinessTask(
                f"verify:{item.skill}", "Resume improvements", f"Verify {item.skill} before relying on it",
                f"Your resume only hints at {item.skill}. If you can demonstrate it, add a specific project or "
                "experience line. If not, treat it as a gap and follow its roadmap steps.",
            ))

    listed_only = [
        i.skill for i in items
        if i.status == STATUS_HAVE and i.evidence and all(_is_skills_list_section(e.section) for e in i.evidence)
    ]

    evidenced = [i for i in items if i.status == STATUS_HAVE and i.evidence]
    no_project_evidence = bool(evidenced) and not any(
        _is_project_section(e.section) for i in evidenced for e in i.evidence
    )

    generic: List[ReadinessTask] = []
    for task in GENERIC_READINESS:
        if task.key == "projects-section" and no_project_evidence:
            task = ReadinessTask(
                task.key, task.group, task.title,
                "None of the skills detected in your resume were found under a recognised Projects heading. "
                "Add or relabel a Projects section listing 2 to 3 projects, each with the skills it demonstrates "
                "and a measurable result or link.",
            )
        elif task.key == "skills-in-context" and listed_only:
            shown = ", ".join(listed_only[:MAX_LISTED_SKILLS_SHOWN])
            extra = len(listed_only) - MAX_LISTED_SKILLS_SHOWN
            more = f" (and {extra} more)" if extra > 0 else ""
            task = ReadinessTask(
                task.key, task.group, "Show your listed skills in action",
                f"Every mention found for these skills sits in a skills list: {shown}{more}. "
                "Add a project or experience bullet that shows what you did with each one.",
            )
        generic.append(task)

    topics = [
        ReadinessTask(f"interview-{n}", "Interview preparation", f"Practise: {topic}",
                      "Answer out loud, then write down what you would improve.")
        for n, topic in enumerate(path.interview_topics, start=1)
    ]

    by_group: Dict[str, List[ReadinessTask]] = {}
    for task in personalised + generic + topics:
        by_group.setdefault(task.group, []).append(task)
    group_order = ["Resume improvements", "GitHub and portfolio", "Interview preparation", "Job applications"]
    return tuple(task for group in group_order for task in by_group.get(group, []))


def _recommend_projects(
    path: CareerPath, unfinished: AbstractSet[str]
) -> Tuple[ProjectRecommendation, ...]:
    """Projects in level order, each annotated with the gaps it would address."""
    indexed = sorted(enumerate(path.projects), key=lambda pair: (LEVEL_ORDER[pair[1].level], pair[0]))
    return tuple(
        ProjectRecommendation(
            project=project,
            gap_skills=tuple(s for s in project.skills if s in unfinished),
            owned_skills=tuple(s for s in project.skills if s not in unfinished),
            task_id=f"project:{project.id}",
        )
        for _, project in indexed
    )


class RuleBasedRoadmapGenerator:
    """Transparent, rule-based roadmap generator (see the module docstring)."""

    name = "Rule-based generator v1"

    def generate(
        self,
        analysis: AnalysisResult,
        path: CareerPath,
        confirmed_skills: FrozenSet[str] = frozenset(),
    ) -> Roadmap:
        results = {r.skill: r for r in analysis.results}

        statuses: Dict[str, str] = {}
        for cs in path.skills:
            result = results.get(cs.skill)
            if result is None or result.status == MISSING:
                statuses[cs.skill] = STATUS_MISSING
            elif result.status == CONFIRMED:
                statuses[cs.skill] = STATUS_HAVE
            elif cs.skill in confirmed_skills:  # uncertain, and the user confirmed it
                statuses[cs.skill] = STATUS_USER_CONFIRMED
            else:
                statuses[cs.skill] = STATUS_VERIFY

        unfinished = {s for s, st in statuses.items() if st in (STATUS_VERIFY, STATUS_MISSING)}
        author_index = {cs.skill: n for n, cs in enumerate(path.skills)}

        items: List[RoadmapItem] = []
        for cs in path.skills:
            plan = SKILL_PLANS[cs.skill]
            status = statuses[cs.skill]
            is_unfinished = cs.skill in unfinished
            unlocks = tuple(
                other.skill for other in path.skills
                if is_unfinished and cs.skill in other.prerequisites and other.skill in unfinished
            )
            blocked_by = tuple(p for p in cs.prerequisites if p in unfinished)
            score = IMPORTANCE_WEIGHT[cs.importance] + (UNLOCK_BONUS if unlocks else 0)
            result = results.get(cs.skill)
            items.append(RoadmapItem(
                skill=cs.skill,
                status=status,
                phase=cs.phase,
                importance=cs.importance,
                priority=_priority_for(score),
                priority_score=score,
                reason=_priority_reason(cs, unlocks, status),
                objective=plan.objective,
                practical_task=plan.practical_task,
                activities=plan.activities,
                completion_criteria=plan.completion_criteria,
                prerequisites=cs.prerequisites,
                blocked_by=blocked_by,
                unlocks=unlocks,
                evidence=result.evidence if result else (),
                analysis_note=result.reason if result else "",
                task_ids=tuple(f"skill:{cs.skill}:{n}" for n in range(len(plan.completion_criteria))),
            ))

        ordered = _order_unfinished([i for i in items if i.needs_work], author_index)

        phases = [
            PhasePlan(n, PHASE_TITLES[n], PHASE_GOALS[n], tuple(i for i in ordered if i.phase == n))
            for n in (1, 2, 3)
        ]
        phases.append(PhasePlan(4, PHASE_TITLES[4], PHASE_GOALS[4], (), _readiness_tasks(path, items)))

        counted = sum(1 for i in items if i.has_skill)
        return Roadmap(
            career=path.name,
            summary=path.summary,
            generator=self.name,
            items=tuple(items),
            phases=tuple(phases),
            start_here=tuple([i for i in ordered if not i.blocked_by][:MAX_START_HERE]),
            projects=_recommend_projects(path, unfinished),
            coverage=coverage_percent(counted, len(items)),
        )


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def build_roadmap(
    resume_text: str,
    career: str,
    confirmed_skills: Iterable[str] = (),
    generator: Optional[RoadmapGenerator] = None,
) -> Roadmap:
    """Build a personalised roadmap for ``career`` from ``resume_text``.

    Args:
        resume_text: the reviewed resume text.
        career: one of :func:`list_careers`.
        confirmed_skills: uncertain skills the user has confirmed they have.
            Names that are not currently uncertain are ignored, so a user can
            never claim a skill the resume does not mention at all.
        generator: optional custom generator; defaults to the rule-based one.

    Raises:
        UnknownCareerError: ``career`` is not a supported career path.
        EmptyResumeError: ``resume_text`` is blank.
        RoadmapError: ``resume_text`` is not text.
    """
    path = get_career_path(career)
    if not isinstance(resume_text, str):
        raise RoadmapError("Resume text must be a string.")
    if not resume_text.strip():
        raise EmptyResumeError(
            "There is no resume text to analyse. Upload and review a resume on the Resume Upload page first."
        )
    confirmed = frozenset(s for s in confirmed_skills if isinstance(s, str))
    analysis = analyze_skills(resume_text, [cs.skill for cs in path.skills], path.name)
    return (generator or RuleBasedRoadmapGenerator()).generate(analysis, path, confirmed)


# --------------------------------------------------------------------------- #
# Progress tracking
# --------------------------------------------------------------------------- #
def item_progress(item: RoadmapItem, completed_ids: AbstractSet[str]) -> Tuple[int, int]:
    """(criteria ticked, total criteria) for one roadmap item."""
    return sum(1 for t in item.task_ids if t in completed_ids), len(item.task_ids)


def summarize_progress(roadmap: Roadmap, completed_ids: Iterable[str]) -> ProgressSummary:
    """Count completed tasks. Ids that are not part of this roadmap are ignored,
    so progress saved for a skill that has since been confirmed cannot inflate it."""
    completed = frozenset(completed_ids)
    rows = []
    for phase in roadmap.phases:
        ids = phase.task_ids
        rows.append(PhaseProgress(phase.number, sum(1 for t in ids if t in completed), len(ids)))
    return ProgressSummary(
        phases=tuple(rows),
        done=sum(r.done for r in rows),
        total=sum(r.total for r in rows),
        projects_done=sum(1 for p in roadmap.projects if p.task_id in completed),
        projects_total=len(roadmap.projects),
    )


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
def roadmap_to_markdown(roadmap: Roadmap, completed_ids: Iterable[str] = ()) -> str:
    """Render the roadmap and current progress as Markdown.

    The export contains skill names and generated advice only.  It never
    includes text from the resume (no evidence snippets), so it is safe to share.
    """
    completed = frozenset(completed_ids)
    progress = summarize_progress(roadmap, completed)

    def box(task_id: str) -> str:
        return "[x]" if task_id in completed else "[ ]"

    names = lambda items: ", ".join(i.skill for i in items) or "none"  # noqa: E731
    lines = [
        f"# SkillForge AI Career Roadmap: {roadmap.career}",
        "",
        f"Generated by: {roadmap.generator}",
        "",
        "> Skill coverage is an estimate of overlap with this role's skill list, not a hiring probability. "
        "Priorities are rules written by the project author, and no learning durations are estimated.",
        "",
        "## Summary",
        f"- Role: {roadmap.summary}",
        f"- Skills required for this path: {roadmap.total_skills}",
        f"- Found in your resume: {names(roadmap.have_items)}",
        f"- To verify: {names(roadmap.verify_items)}",
        f"- Missing: {names(roadmap.missing_items)}",
        f"- Resume coverage: {roadmap.coverage}%",
        f"- Roadmap progress: {progress.percent}% ({progress.done} of {progress.total} tasks)",
        "",
    ]

    if roadmap.start_here:
        lines.append("## Start here")
        for n, item in enumerate(roadmap.start_here, start=1):
            lines.append(f"{n}. {item.skill} ({item.priority} priority)")
        lines.append("")

    for phase in roadmap.phases:
        lines += [f"## Phase {phase.number}: {phase.title}", phase.goal, ""]
        if phase.number < 4:
            if not phase.items:
                lines += ["Nothing needed in this phase based on your resume.", ""]
            for item in phase.items:
                verify = " - verify first" if item.status == STATUS_VERIFY else ""
                lines += [
                    f"### {item.skill} ({item.priority} priority{verify})",
                    f"- Why: {item.reason}",
                    f"- Objective: {item.objective}",
                    f"- Practical task: {item.practical_task}",
                ]
                if item.blocked_by:
                    lines.append(f"- Do these first: {', '.join(item.blocked_by)}")
                lines.append("- Completion criteria:")
                lines += [f"  - {box(tid)} {text}" for tid, text in zip(item.task_ids, item.completion_criteria)]
                lines.append("")
        else:
            group = None
            for task in phase.readiness_tasks:
                if task.group != group:
                    group = task.group
                    lines += [f"### {group}"]
                lines.append(f"- {box(task.task_id)} **{task.title}**: {task.detail}")
            lines.append("")

    lines.append("## Project ideas")
    for rec in roadmap.projects:
        gaps = f" (helps demonstrate: {', '.join(rec.gap_skills)})" if rec.gap_skills else ""
        lines += [
            f"### {rec.project.title} ({rec.project.level})",
            f"- {box(rec.task_id)} Built",
            f"- {rec.project.description}{gaps}",
            f"- Deliverables: {'; '.join(rec.project.deliverables)}",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"