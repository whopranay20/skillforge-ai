export const levels = ["Beginner", "Some experience", "Experienced"];
export const timeOptions = [30, 60, 120, 240];
export const styles = ["Reading", "Examples", "Exercises", "Projects"];
export const categories = ["Technology", "Creative arts", "Business", "Languages", "Everyday skills"];

export function skillKey(name) {
    return name.trim().normalize("NFKC").replace(/\s+/g, " ").toLowerCase();
}

export function profileFrom(form) {
    const skill = String(form.get("skill") ?? "").trim().replace(/\s+/g, " ");
    const goal = String(form.get("goal") ?? "").trim();
    const level = String(form.get("level"));
    const style = String(form.get("style"));
    const minutes = Number(form.get("minutes"));
    if (!skill || skill.length > 70) throw new Error("Enter a skill name using up to 70 characters.");
    if (goal.length < 5 || goal.length > 180) throw new Error("Describe your goal in 5 to 180 characters.");
    if (!levels.includes(level) || !timeOptions.includes(minutes) || !styles.includes(style)) {
        throw new Error("Choose an experience level, time budget, and learning style.");
    }
    return { skill, goal, level, style, minutes };
}

export function freshState() {
    return { version: 1, active: "", saved: [], plans: [], activity: [] };
}

export function readState(storage, key) {
    try {
        const raw = storage.getItem(key);
        if (!raw) return {state: freshState(), writable: true};
        const state = JSON.parse(raw);
        if (state.version !== 1 || typeof state.active !== "string" ||
            !Array.isArray(state.saved) || !state.saved.every(name => typeof name === "string") ||
            !Array.isArray(state.activity) || !state.activity.every(event => event &&
                typeof event.text === "string" && Number.isFinite(event.at) && Math.abs(event.at) <= 8.64e15) ||
            !Array.isArray(state.plans) || !state.plans.every(validPlan)) {
            throw new Error("Invalid saved learning data");
        }
        return {state, writable: true};
    } catch {
        return {state: freshState(), writable: false};
    }
}

function validPlan(plan) {
    return plan && typeof plan.skill === "string" && typeof plan.goal === "string" &&
        levels.includes(plan.level) && styles.includes(plan.style) && timeOptions.includes(plan.minutes) &&
        typeof plan.paused === "boolean" && typeof plan.last === "string" &&
        Array.isArray(plan.completed) && plan.completed.every(id => typeof id === "string") &&
        plan.notes && typeof plan.notes === "object" && !Array.isArray(plan.notes) &&
        Object.values(plan.notes).every(note => typeof note === "string") &&
        (plan.assessments === undefined || Array.isArray(plan.assessments) &&
            plan.assessments.length <= 40 && plan.assessments.every(validAssessment));
}

function validAssessment(item) {
    return item && typeof item.lesson === "string" && typeof item.version === "string" &&
        typeof item.correct === "boolean" && Number.isFinite(item.at) && Math.abs(item.at) <= 8.64e15;
}

export function findPlan(state, name = state.active) {
    return state.plans.find(plan => skillKey(plan.skill) === skillKey(name));
}

export function savePlan(state, profile) {
    const current = findPlan(state, profile.skill);
    if (current) Object.assign(current, profile);
    else state.plans.push({...profile, completed: [], notes: {}, assessments: [], last: "", paused: false});
    state.active = profile.skill;
    return findPlan(state);
}

const styleSteps = {
    Reading: "Read the explanation, then write a one-sentence summary in your own words.",
    Examples: "Trace the example and point out one decision that changed the result.",
    Exercises: "Try the task first, then use the example to check your approach.",
    Projects: "Save one small artifact from this lesson to use in your final project.",
};

export function buildCourse(plan, catalog) {
    const example = catalog.find(item => skillKey(item.name) === skillKey(plan.skill));
    const intro = example?.principle || "Start with a small action you can observe and repeat. Pick a beginner resource from a trusted teacher or organization to learn that action.";
    const demo = example?.example || "Watch a worked example of the action you picked. Record the starting point, the first action, and the result so you can repeat it.";
    const exercise = example?.exercise || "Try the same action yourself with safe, familiar materials or a low-stakes example. Record one thing that worked and one point to check.";
    const challenge = example?.challenge || "Repeat the exercise after changing one condition. Compare both outcomes and identify a question to take back to your source.";
    const deliverable = example?.project || "Make a small demonstration that uses one technique and briefly shows how you checked the result.";
    const rubric = example?.rubric || "State what you tried, point to an observable result, and name one specific change for your next attempt.";
    const level = levels.indexOf(plan.level);
    const base = Math.min(18, Math.max(6, Math.floor(plan.minutes / 5)));
    const scope = plan.minutes <= 60
        ? "Keep this to one attempt and a brief note."
        : "Try a second variant, then spend a few minutes comparing your results.";
    const project = {
        title: "Mini project",
        description: deliverable,
        goal: `Connect your final artifact to your goal: ${plan.goal}.`,
    };
    const simpleText = {
        foundation: example?.plain || "Choose one basic thing to try. Decide what you should see if it works.",
        example: "Follow the example once. Pause after the first action and check what changed.",
        practice: "Pick one part of the practice task. Try it once and record what you notice.",
        review: "Look at your two attempts side by side. Name one difference you can see.",
        "project-plan": "Choose one small thing to make. Write down how you will know when it is ready.",
        "project-build": "Make a small first version. Then check the one thing you decided mattered most.",
    };
    const lesson = (id, title, objective, content, task, weight = 1) => ({
        id, title, objective, content, task, rubric, minutes: Math.ceil(base * weight),
        takeaway: `${objective} ${styleSteps[plan.style]}`,
        simple: `Do one part at a time. ${simpleText[id]} ${scope}`,
        advanced: `${challenge} Explain what you would do differently and why.`,
    });

    const modules = [
        {
            title: ["Foundations", "Refresh the fundamentals", "Set an advanced baseline"][level],
            objective: "Identify the core technique and establish a starting point.",
            lessons: [
                {...lesson("foundation", "Find your starting point", "Identify the main idea and an outcome you can observe.",
                    level === 0 ? intro : `${intro} Take a first attempt from memory. Mark where your process slows down, then compare it with the example.`,
                    level === 2 ? challenge : "Describe what a successful first attempt would look like."), quiz: example?.quiz},
                lesson("example", "Walk through an example", "Explain how the example reaches its result.", demo,
                    "Label the first action, the result, and one decision that mattered."),
            ],
        },
        {
            title: "Guided practice",
            objective: "Repeat the technique and improve a specific part of the result.",
            lessons: [
                lesson("practice", "Try it yourself", "Complete a small practice attempt and record the result.",
                    `${exercise} ${scope}`, level === 2 ? challenge : exercise, 1.3),
                lesson("review", "Review and improve", "Change one variable and compare both attempts.",
                    challenge, "Record what changed and choose one improvement for your next attempt.", 1.15),
            ],
        },
        {
            title: "Apply it in a project",
            objective: "Create something small that demonstrates the technique.",
            lessons: [
                lesson("project-plan", "Scope your mini project", "Choose a deliverable and define how you will review it.",
                    `${project.description} ${project.goal}`,
                    "Write down the deliverable, its audience, and one observable success criterion."),
                lesson("project-build", "Build and reflect", "Finish a first version and review it against your criterion.",
                    `Work in a small first pass. ${scope} Compare what you made with your original goal.`,
                    `${project.description} Keep a short reflection on what you would improve next.`, 1.6),
            ],
        },
    ];
    const syllabus = example?.syllabus;
    if (syllabus) {
        for (const module of modules) {
            module.lessons = module.lessons.map(item => {
                const authored = syllabus.lessons[item.id];
                return {
                    ...item, ...authored,
                    takeaway: `${authored.objective} ${styleSteps[plan.style]}`,
                };
            });
        }
    }
    const lessons = modules.flatMap(module => module.lessons);
    const minutes = lessons.reduce((sum, item) => sum + item.minutes, 0);
    return {
        modules, lessons, project, minutes, weeks: Math.max(1, Math.ceil(minutes / plan.minutes)),
        curated: Boolean(example?.principle), demo, authored: Boolean(syllabus), version: syllabus?.version ?? "guided-v1",
    };
}

export function recordAssessment(plan, course, lesson, answer, now = Date.now()) {
    if (!lesson.quiz || !Number.isInteger(answer) || answer < 0 || answer >= lesson.quiz.options.length) {
        return null;
    }
    const correct = answer === lesson.quiz.correct;
    plan.assessments = [...(plan.assessments || []), {
        lesson: lesson.id, version: course.version, correct, at: now,
    }].slice(-40);
    return correct;
}

export function assessmentSummary(plan, course) {
    const eligible = new Map(course.lessons.filter(lesson => lesson.quiz).map(lesson => [lesson.id, lesson]));
    const attempts = (plan.assessments || []).filter(item => item.version === course.version && eligible.has(item.lesson));
    const latest = new Map(attempts.map(item => [item.lesson, item.correct]));
    return {
        attempts, total: eligible.size, correct: [...latest.values()].filter(Boolean).length,
        revision: [...latest].filter(([, correct]) => !correct).map(([id]) => eligible.get(id)),
    };
}

export function nextLesson(plan, course) {
    return course.lessons.find(lesson => lesson.id === plan.last && !plan.completed.includes(lesson.id)) ||
        course.lessons.find(lesson => !plan.completed.includes(lesson.id)) || course.lessons[0];
}
