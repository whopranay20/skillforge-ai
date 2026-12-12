function progress(plan, course) {
    const done = course.lessons.filter(lesson => plan.completed.includes(lesson.id)).length;
    return `<div class="course-progress"><progress value="${done}" max="${course.lessons.length}" aria-label="Lessons completed"></progress>
        <span>${done} of ${course.lessons.length} lessons complete</span></div>`;
}

function planView(plan, course) {
    if (!plan) return `${heading("Learning path")}${empty("Choose a skill first",
        "Set a goal to create a path with practice and a mini project.", button("Discover skills", "nav", "discover", "primary"))}`;
    const assessment = assessmentSummary(plan, course);
    return `${heading(plan.skill, plan.goal)}
    <div class="split">
        <div class="stack">
            ${course.modules.map((module, index) => `<section class="panel module">
                <div class="module-title"><span class="module-number" aria-hidden="true">${index + 1}</span>
                <div><h2>${escapeHtml(module.title)}</h2><p>${escapeHtml(module.objective)}</p></div></div>
                <ul class="plain lesson-list">${module.lessons.map(lesson => `<li>
                    <div><strong>${escapeHtml(lesson.title)}</strong><small>${lesson.minutes} min estimated${plan.completed.includes(lesson.id) ? " · Complete" : ""}</small></div>
                    ${button(`Open ${lesson.title}`, "open-lesson", lesson.id)}
                </li>`).join("")}</ul>
            </section>`).join("")}
        </div>
        <aside class="stack">
            <section class="panel"><h2>Plan details</h2><p>${escapeHtml(plan.level)} · ${escapeHtml(plan.style)}</p>
                <p>${plan.minutes} min/week · About ${course.weeks} ${course.weeks === 1 ? "week" : "weeks"}</p>
                <p class="quiet">Effort is an estimate you can adjust as you practice.</p>
                ${plan.paused ? `<p class="tag">Paused</p>` : ""}
                ${progress(plan, course)}
                <div class="actions">
                    ${button(plan.paused ? "Resume goal" : "Continue learning", plan.paused ? "pause" : "continue", "", "primary")}
                    ${button("Edit goal", "edit")}
                    ${plan.paused ? "" : button("Pause goal", "pause")}
                </div>
            </section>
            <section class="panel project"><h2>${escapeHtml(course.project.title)}</h2>
                <p>${escapeHtml(course.project.description)}</p>
                <p>${escapeHtml(course.project.goal)}</p>
            </section>
            ${course.authored ? `<p class="quiet">Authored curriculum · ${escapeHtml(course.version)}</p>` : ""}
            ${assessment.total ? `<section class="panel">
                <h2>Knowledge checks</h2>
                <p>${assessment.correct} of ${assessment.total} checks correct on the latest attempt.</p>
                ${assessment.revision.length ? button("Review a knowledge check", "open-lesson", assessment.revision[0].id) : ""}
                <p class="quiet">Completion records activity. Knowledge checks record practice results.</p>
            </section>` : ""}
            ${course.curated ? "" : `<p class="quiet">This path uses a general template. Bring a trusted learning resource for subject-specific instruction.</p>`}
        </aside>
    </div>`;
}

function lessonView(plan, course, lesson, ui) {
    if (!plan || !lesson) return `${heading("Lesson")}${empty("Your workspace is ready",
        "Open a lesson from a learning path when you’re ready to practice.", button("Open learning path", "nav", "plan", "primary"))}`;
    const content = ui.explanation === "simple" ? lesson.simple : ui.explanation === "advanced" ? lesson.advanced : lesson.content;
    const index = course.lessons.indexOf(lesson);
    const complete = plan.completed.includes(lesson.id);
    const next = course.lessons[index + 1];
    const attempts = assessmentSummary(plan, course).attempts.filter(item => item.lesson === lesson.id);
    const last = attempts.at(-1);
    const history = last ? `<p class="quiet" role="status" data-assessment-history>${attempts.length} attempts · Latest result:
        ${last.correct ? "Correct." : "Review recommended."}</p>` : `<p class="quiet" role="status" data-assessment-history></p>`;
    const check = lesson.quiz ? `<fieldset><legend>${escapeHtml(lesson.quiz.prompt)}</legend>
        ${lesson.quiz.options.map((choice, i) => `<label class="choice">
            <input type="radio" name="answer" value="${i}" required ${String(i) === ui.answer ? "checked" : ""}> ${escapeHtml(choice)}
        </label>`).join("")}</fieldset>` :
        `<p>${escapeHtml(lesson.task)}</p><label>What did you try and what happened?
            <textarea name="answer" maxlength="1200" rows="3" required minlength="10">${escapeHtml(ui.answer)}</textarea>
        </label>`;
    return `<div class="back-row">${button("Back to learning path", "nav", "plan", "text-button")}</div>
    ${heading(lesson.title, `${plan.skill} · Lesson ${index + 1} of ${course.lessons.length} · About ${lesson.minutes} min`)}
    <div class="split lesson-layout"><div class="stack">
        <article class="panel lesson-body"><h2>${escapeHtml(lesson.objective)}</h2><p>${escapeHtml(content)}</p>
            <div class="actions">
                ${button("Simpler explanation", "explain", ui.explanation === "simple" ? "" : "simple")}
                ${button("Go deeper", "explain", ui.explanation === "advanced" ? "" : "advanced")}
            </div>
            <div class="example"><h3>Example</h3><p>${escapeHtml(lesson.workedExample || course.demo)}</p></div>
            <h3>Key takeaway</h3><p>${escapeHtml(lesson.takeaway)}</p>
        </article>
        <form class="panel" id="lesson-check"><h2>${lesson.quiz ? "Knowledge check" : "Practice task"}</h2>${check}
            <button type="submit" class="button primary">${lesson.quiz ? "Check answer" : "Get a review prompt"}</button>
            <p class="feedback ${ui.feedback ? "has-feedback" : ""}" role="status">${escapeHtml(ui.feedback)}</p>
            ${lesson.quiz ? history : ""}
        </form>
        <div class="actions">
            ${complete ? `<span class="tag">Lesson complete</span>` : button("Mark lesson complete", "complete", "", "primary")}
            ${next ? button("Next lesson", "open-lesson", next.id) : button("View learning path", "nav", "plan")}
        </div>
    </div><aside class="stack">
        <section class="panel"><h2>Your progress</h2>${progress(plan, course)}</section>
        <form class="panel" id="lesson-notes"><h2>Notes</h2><label>Notes for this lesson
            <textarea name="notes" rows="6" maxlength="2000" placeholder="What do you want to remember?">${escapeHtml(ui.notes)}</textarea>
            </label><button type="submit" class="button secondary">Save notes</button>
            <p class="quiet note-status" role="status">${ui.noteSaved ? "Notes saved." : ""}</p>
        </form>
    </aside></div>`;
}
