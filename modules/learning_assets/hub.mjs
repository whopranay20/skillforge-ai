const storageKey = "skillforge.learning.v1";
const defaults = {skill: "", goal: "", level: "Beginner", minutes: 60, style: "Examples"};

export default function mountLearningHub({parentElement, data}) {
    const root = parentElement.querySelector(".sf-learning");
    if (!root) return;
    if (!Array.isArray(data?.catalog)) {
        root.innerHTML = '<p role="alert">The learning catalog is unavailable. Reload the workspace to try again.</p>';
        return;
    }
    const catalog = data.catalog;
    const storage = {
        getItem: key => window.localStorage.getItem(key),
        setItem: (key, value) => window.localStorage.setItem(key, value),
        removeItem: key => window.localStorage.removeItem(key),
    };
    const restored = readState(storage, storageKey);
    const state = restored.state;
    let writable = restored.writable;
    let storageMessage = writable ? "" :
        "Saved learning data could not be loaded. You can continue in this tab for now.";
    const ui = {
        view: "dashboard", query: "", category: "All skills", notice: "",
        profile: defaults, editing: false, lesson: "", explanation: "", answer: "", feedback: "",
        notes: "", noteSaved: false,
    };
    const drafts = new Map();
    const events = new AbortController();

    const currentCourse = () => {
        const plan = findPlan(state);
        return [plan, plan ? buildCourse(plan, catalog) : null];
    };
    const currentLesson = () => {
        const [plan, course] = currentCourse();
        return [plan, course, course?.lessons.find(lesson => lesson.id === ui.lesson)];
    };
    const noteKey = (plan, lesson) => JSON.stringify([skillKey(plan.skill), lesson.id]);

    function persist() {
        if (!writable) return false;
        try {
            storage.setItem(storageKey, JSON.stringify(state));
            return true;
        } catch {
            writable = false;
            storageMessage = "Browser storage is unavailable. Your changes will stay in this tab until you leave.";
            return false;
        }
    }

    function record(text) {
        state.activity.unshift({text, at: Date.now()});
        state.activity = state.activity.slice(0, 20);
    }

    function render(focus = false) {
        const [plan, course, lesson] = currentLesson();
        let content;
        switch (ui.view) {
            case "discover": content = discover(state, ui, catalog); break;
            case "onboarding": content = onboarding(ui.profile, ui.editing); break;
            case "plan": content = planView(plan, course); break;
            case "data": content = learningData(state); break;
            case "lesson": content = lessonView(plan, course, lesson, ui); break;
            default: content = dashboard(state, catalog);
        }
        root.innerHTML = shell(ui.view, ui.notice, storageMessage, content);
        if (focus) root.querySelector("h1")?.focus();
    }

    function openView(view, notice = "") {
        ui.view = view;
        ui.notice = notice;
        render(true);
    }

    function configure(name, editing = false) {
        const plan = name ? findPlan(state, name) : null;
        ui.profile = plan || {...defaults, skill: name};
        ui.editing = editing || Boolean(plan);
        openView("onboarding");
    }

    function openLesson(id) {
        const [plan, course] = currentCourse();
        if (!course) {
            openView("lesson");
            return;
        }
        const lesson = course.lessons.find(item => item.id === id) || nextLesson(plan, course);
        ui.lesson = lesson.id;
        ui.answer = "";
        ui.feedback = "";
        ui.explanation = "";
        ui.noteSaved = false;
        ui.notes = drafts.get(noteKey(plan, lesson)) ?? plan.notes[lesson.id] ?? "";
        plan.last = lesson.id;
        persist();
        openView("lesson");
    }

    function selectPlan(name) {
        if (findPlan(state, name)) {
            state.active = name;
            ui.lesson = "";
            persist();
        }
        openView("plan");
    }

    function changeCategory(button) {
        ui.category = button.dataset.value;
        root.querySelectorAll("[data-action=category]").forEach(chip => {
            chip.setAttribute("aria-pressed", String(chip === button));
        });
        root.querySelector("#skill-results").innerHTML = searchResults(state, ui, catalog);
    }

    function toggleSaved(name) {
        const existing = state.saved.findIndex(item => skillKey(item) === skillKey(name));
        if (existing === -1) state.saved.push(name);
        else state.saved.splice(existing, 1);
        persist();
        ui.notice = existing === -1 ? `Saved ${name}.` : `Removed ${name} from saved skills.`;
        render();
        const matchingButton = [...root.querySelectorAll('[data-action="save-skill"]')]
            .find(button => skillKey(button.dataset.value) === skillKey(name));
        (matchingButton || root.querySelector("h1"))?.focus({preventScroll: true});
    }

    function completeLesson() {
        const [plan, course, lesson] = currentLesson();
        if (!lesson || plan.completed.includes(lesson.id)) return;
        plan.completed.push(lesson.id);
        record(`Completed ${lesson.title} in ${plan.skill}.`);
        persist();
        ui.notice = plan.completed.length === course.lessons.length ? "You completed this learning path." :
            "Lesson complete. Pick up the next one whenever you’re ready.";
        render();
        root.querySelector('[data-action="open-lesson"], [data-action="nav"][data-value="plan"]')?.focus({preventScroll: true});
    }

    root.addEventListener("click", event => {
        const control = event.target.closest("button[data-action]");
        if (!control) return;
        const {action, value} = control.dataset;
        switch (action) {
            case "nav":
                if (value === "lesson") openLesson(ui.lesson);
                else openView(value);
                break;
            case "category": changeCategory(control); break;
            case "save-skill": toggleSaved(value); break;
            case "configure": configure(value); break;
            case "edit": configure(state.active, true); break;
            case "open-plan": selectPlan(value); break;
            case "continue": openLesson(); break;
            case "open-lesson": openLesson(value); break;
            case "complete": completeLesson(); break;
            case "explain":
                ui.explanation = value;
                render();
                [...root.querySelectorAll('[data-action="explain"]')]
                    .find(button => button.textContent === control.textContent)?.focus({preventScroll: true});
                break;
            case "pause": {
                const plan = findPlan(state);
                if (!plan) break;
                plan.paused = !plan.paused;
                const message = plan.paused ? `Paused ${plan.skill}.` : `Resumed ${plan.skill}.`;
                record(message);
                persist();
                openView("plan", message);
                break;
            }
            case "export": {
                const url = URL.createObjectURL(new Blob([JSON.stringify(state, null, 2)], {type: "application/json"}));
                const link = document.createElement("a");
                link.href = url;
                link.download = "skillforge-learning.json";
                root.appendChild(link);
                link.click();
                link.remove();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
                break;
            }
            case "demo":
                if (!findPlan(state, "SQL")) {
                    savePlan(state, {...defaults, skill: "SQL", goal: "Use SQL to answer questions about a sales table."});
                    record("Started the SQL demo.");
                }
                selectPlan("SQL");
                break;
        }
    }, {signal: events.signal});

    root.addEventListener("input", event => {
        const field = event.target;
        if (field.id === "search-skill") {
            ui.query = field.value;
            root.querySelector("#skill-results").innerHTML = searchResults(state, ui, catalog);
        } else if (field.form?.id === "lesson-notes") {
            const [plan, , lesson] = currentLesson();
            ui.notes = field.value;
            ui.noteSaved = false;
            root.querySelector(".note-status").textContent = "";
            drafts.set(noteKey(plan, lesson), ui.notes);
        } else if (field.form?.id === "lesson-check") {
            ui.answer = field.value;
        }
    }, {signal: events.signal});

    root.addEventListener("submit", event => {
        const form = event.target;
        event.preventDefault();
        const input = new FormData(form);
        if (form.id === "learning-reset") {
            if (input.get("confirmation") !== "RESET") return;
            try {
                storage.removeItem(storageKey);
                Object.assign(state, freshState());
                drafts.clear();
                writable = true;
                storageMessage = "";
                openView("data", "Browser learning data cleared.");
            } catch {
                storageMessage = "The browser did not allow this data to be cleared.";
                render();
            }
        } else if (form.id === "learning-profile") {
            try {
                const profile = profileFrom(input);
                const exists = findPlan(state, profile.skill);
                savePlan(state, profile);
                ui.lesson = "";
                record(exists ? `Updated your ${profile.skill} goal.` : `Started a ${profile.skill} plan.`);
                persist();
                openView("plan", exists ? "Goal updated." : "Your learning plan is ready.");
            } catch (error) {
                form.querySelector(".form-error").textContent = error.message;
            }
        } else if (form.id === "lesson-check") {
            const [plan, course, lesson] = currentLesson();
            ui.answer = String(input.get("answer") ?? "").trim();
            if (lesson.quiz) {
                const correct = recordAssessment(plan, course, lesson, ui.answer ? Number(ui.answer) : NaN);
                if (correct === null) return;
                const prefix = correct ? "That’s right." : "Take another look.";
                ui.feedback = `${prefix} ${lesson.quiz.feedback}`;
                const count = assessmentSummary(plan, course).attempts.filter(item => item.lesson === lesson.id).length;
                form.querySelector("[data-assessment-history]").textContent =
                    `${count} attempts · Latest result: ${correct ? "Correct." : "Review recommended."}`;
                persist();
            } else {
                ui.feedback = ui.answer.length < 10 ? "Add a little more detail about what you tried." :
                    `Use this checklist to review your work. ${lesson.rubric}`;
            }
            const result = form.querySelector(".feedback");
            result.classList.add("has-feedback");
            result.textContent = ui.feedback;
        } else if (form.id === "lesson-notes") {
            const [plan, , lesson] = currentLesson();
            plan.notes[lesson.id] = String(input.get("notes") ?? "").slice(0, 2000);
            ui.notes = plan.notes[lesson.id];
            drafts.delete(noteKey(plan, lesson));
            const saved = persist();
            ui.noteSaved = saved;
            if (!saved) {
                ui.notice = "Notes saved for this tab.";
                render();
                root.querySelector("[name=notes]")?.focus({preventScroll: true});
            } else {
                form.querySelector(".note-status").textContent = "Notes saved.";
            }
        }
    }, {signal: events.signal});

    if (data.initialView === "data") ui.view = "data";
    else if (typeof data.suggestedSkill === "string" && data.suggestedSkill.trim()) {
        const skill = data.suggestedSkill.trim();
        const existing = findPlan(state, skill);
        if (existing) {
            state.active = existing.skill;
            ui.view = "plan";
        } else {
            ui.profile = {...defaults, skill};
            ui.view = "onboarding";
        }
    }
    render();
    return () => events.abort();
}
