const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char =>
    ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[char]);

const button = (label, action, value = "", tone = "secondary") =>
    `<button type="button" class="button ${tone}" data-action="${action}" data-value="${escapeHtml(value)}">${escapeHtml(label)}</button>`;

const option = (value, current, label = value) =>
    `<option value="${escapeHtml(value)}" ${value === current ? "selected" : ""}>${escapeHtml(label)}</option>`;

function shell(view, notice, storageMessage, content) {
    const nav = [["dashboard", "Dashboard"], ["discover", "Discover"], ["plan", "Learning path"], ["lesson", "Lesson"], ["data", "Data"]];
    return `<div class="hub-top">
        <span class="brand"><span class="brand-icon" aria-hidden="true">S</span> Learning Hub</span>
        <nav aria-label="Learning workspace">${nav.map(([id, label]) =>
            `<button type="button" data-action="nav" data-value="${id}" ${id === view ? 'aria-current="page"' : ""}>${label}</button>`
        ).join("")}</nav>
    </div>
    <p class="status ${notice ? "has-status" : ""}" role="status">${escapeHtml(notice)}</p>
    ${storageMessage ? `<p class="warning" role="alert">${escapeHtml(storageMessage)}</p>` : ""}
    ${content}
    <footer class="hub-footer">Demo mode · Lessons use authored examples and local planning rules. Progress and notes are stored in this browser when storage is available.</footer>`;
}

function heading(title, detail = "") {
    return `<header class="page-header"><h1 tabindex="-1">${escapeHtml(title)}</h1>
        ${detail ? `<p>${escapeHtml(detail)}</p>` : ""}</header>`;
}

function empty(title, copy, action) {
    return `<div class="empty"><h2>${escapeHtml(title)}</h2><p>${escapeHtml(copy)}</p>${action || ""}</div>`;
}

function savedSkills(state) {
    if (!state.saved.length) return `<p class="quiet">Save skills in Discover to find them here later.</p>`;
    return `<ul class="plain saved-list">${state.saved.map(name => `<li>
        ${button(name, "configure", name, "text-button")}
        ${button(`Remove ${name}`, "save-skill", name, "subtle")}
    </li>`).join("")}</ul>`;
}

function dashboard(state, catalog) {
    const activePlan = findPlan(state);
    const activeCourse = activePlan && buildCourse(activePlan, catalog);
    const done = state.plans.reduce((sum, plan) =>
        sum + buildCourse(plan, catalog).lessons.filter(lesson => plan.completed.includes(lesson.id)).length, 0);
    return `<header class="hero">
        <div><h1 tabindex="-1">Make your next skill a habit.</h1>
        <p>Pick something you want to learn. Build a plan that fits your time, then practice at your own pace.</p>
        <div class="actions">
            ${button(activePlan && !activePlan.paused ? "Continue learning" : "Set a learning goal",
                activePlan && !activePlan.paused ? "continue" : "configure", "", "primary")}
            ${button("Browse skills", "nav", "discover", "hero-button")}
        </div></div>
        <div class="hero-aside">
            ${activePlan ? `<p class="eyebrow">Current goal</p><h2>${escapeHtml(activePlan.skill)}</h2>
                <p>${escapeHtml(activePlan.goal)}</p>${progress(activePlan, activeCourse)}` :
                `<p class="eyebrow">Sample path</p><h2>Ask questions with SQL</h2>
                <p>Try a short query, check your understanding, and plan a small data project.</p>
                ${button("Try the SQL demo", "demo", "", "hero-button")}`}
        </div>
    </header>
    <section class="stats" aria-label="Learning summary">
        <div><strong>${done}</strong><span>Lessons completed</span></div>
        <div><strong>${state.plans.filter(plan => !plan.paused).length}</strong><span>Active goals</span></div>
        <div><strong>${state.saved.length}</strong><span>Saved skills</span></div>
    </section>
    <div class="split">
        <section class="panel"><h2>Your goals</h2>${state.plans.length ?
            `<ul class="plain goals">${state.plans.map(plan => `<li><div><strong>${escapeHtml(plan.skill)}</strong>
                <p>${escapeHtml(plan.goal)}</p><small>${plan.paused ? "Paused" : `${plan.minutes} min/week`}</small></div>
                ${button("View goal", "open-plan", plan.skill)}</li>`).join("")}</ul>` :
            `<p class="quiet">Choose a skill when you’re ready to start.</p>`}</section>
        <div class="stack">
            <section class="panel"><h2>Saved skills</h2>${savedSkills(state)}</section>
            <section class="panel"><h2>Recent activity</h2>${state.activity.length ?
                `<ul class="plain activity">${state.activity.slice(0, 5).map(event => `<li>${escapeHtml(event.text)}
                    <time datetime="${new Date(event.at).toISOString()}">${escapeHtml(new Date(event.at).toLocaleDateString())}</time>
                </li>`).join("")}</ul>` : `<p class="quiet">Your first learning activity will appear here.</p>`}</section>
        </div>
    </div>`;
}

function discover(state, ui, catalog) {
    return `${heading("Discover skills", "Explore a category or type a skill you want to learn.")}
    <form id="skill-search" class="search" role="search">
        <label for="search-skill">Search for a skill</label>
        <input type="search" id="search-skill" value="${escapeHtml(ui.query)}" maxlength="70" placeholder="Try SQL, watercolor, Spanish…">
    </form>
    <div class="chips" aria-label="Skill categories">${["All skills", ...categories, "Saved"].map(category =>
        `<button type="button" class="chip" data-action="category" data-value="${category}"
            aria-pressed="${category === ui.category}">${category}</button>`).join("")}</div>
    <div id="skill-results">${searchResults(state, ui, catalog)}</div>`;
}

function searchResults(state, ui, catalog) {
    const query = skillKey(ui.query);
    const saved = new Set(state.saved.map(skillKey));
    const customSaved = state.saved.filter(name => !catalog.some(item => skillKey(item.name) === skillKey(name)))
        .map(name => ({name, category: "Custom skill", summary: "Build a path around a resource and a goal you choose."}));
    const matches = [...catalog, ...customSaved].filter(item =>
        (ui.category === "All skills" || item.category === ui.category || (ui.category === "Saved" && saved.has(skillKey(item.name)))) &&
        skillKey(`${item.name} ${item.summary}`).includes(query));
    const exact = [...catalog, ...customSaved].some(item => skillKey(item.name) === query);
    const custom = query && !exact ? `<article class="skill-card custom-card">
        <span class="tag">Custom skill</span><h2>${escapeHtml(ui.query.trim())}</h2>
        <p>Create a guided practice plan using a trusted resource you choose.</p>
        <div class="actions">${button("Plan this skill", "configure", ui.query.trim(), "primary")}
        ${button("Save skill", "save-skill", ui.query.trim())}</div></article>` : "";
    return `<p class="result-count" role="status">${matches.length} ${matches.length === 1 ? "skill" : "skills"} found</p>
        <div class="skill-grid">${matches.map(item => `<article class="skill-card">
            <span class="tag">${escapeHtml(item.category)}</span><h2>${escapeHtml(item.name)}</h2><p>${escapeHtml(item.summary)}</p>
            <div class="actions">${button("Plan this skill", "configure", item.name, "primary")}
            ${button(saved.has(skillKey(item.name)) ? "Remove saved skill" : "Save skill", "save-skill", item.name)}</div>
        </article>`).join("")}${custom}</div>
        ${matches.length || custom ? "" : empty("No skills here yet", "Try another search or choose All skills.", "")}`;
}

function onboarding(profile, editing) {
    return `${heading(editing ? "Edit your goal" : "Set a learning goal", "A few details help the demo choose a useful starting point.")}
    <form class="panel goal-form" id="learning-profile">
        <div class="fields">
            <label>Skill <input name="skill" required maxlength="70" value="${escapeHtml(profile.skill)}"
                placeholder="For example, watercolor" ${editing ? "readonly" : ""}></label>
            <label>Current experience <select name="level">${levels.map(level => option(level, profile.level)).join("")}</select></label>
        </div>
        <label>What would you like to do? <textarea name="goal" required minlength="5" maxlength="180"
            rows="2" placeholder="For example, paint a postcard for a friend">${escapeHtml(profile.goal)}</textarea></label>
        <div class="fields">
            <label>Time you can spend each week <select name="minutes">${timeOptions.map(time => option(time, profile.minutes, `${time} minutes`)).join("")}</select></label>
            <label>Preferred learning style <select name="style">${styles.map(style => option(style, profile.style)).join("")}</select></label>
        </div>
        <p class="form-error" role="alert"></p>
        <div class="actions"><button class="button primary" type="submit">${editing ? "Save changes" : "Build my plan"}</button>
            ${button(editing ? "Cancel" : "Skip for now", "nav", editing ? "plan" : "dashboard")}</div>
    </form>`;
}


function learningData(state) {
    return `${heading("Learning data", "Your learning activity is stored in this browser for this app address.")}
    <div class="split">
        <section class="panel"><h2>Export</h2><p>Includes your saved skills, plans, notes, and activity.</p>
            <details><summary>Preview JSON</summary><pre style="white-space:pre-wrap">${escapeHtml(JSON.stringify(state, null, 2))}</pre></details>
            <div class="actions">${button("Download learning data", "export", "", "primary")}</div>
        </section>
        <form class="panel" id="learning-reset"><h2>Clear browser learning data</h2>
            <p>Clears the learning records for this app address. The SQLite career workspace is managed separately.</p>
            <label>Type RESET to confirm <input name="confirmation" required pattern="RESET"></label>
            <button type="submit" class="button secondary">Clear learning data</button>
        </form>
    </div>`;
}
