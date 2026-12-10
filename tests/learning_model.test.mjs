import test from "node:test";
import assert from "node:assert/strict";

import {buildCourse, freshState, nextLesson, profileFrom, readState, savePlan, skillKey}
    from "../modules/learning_assets/model.mjs";

const beginner = {skill: "Watercolor", goal: "Paint a postcard", level: "Beginner", style: "Examples", minutes: 30};

test("profiles validate required fields and supported choices", () => {
    const from = values => profileFrom(new Map(Object.entries(values)));
    assert.deepEqual(from({...beginner, skill: "  Watercolor   "}), beginner);
    assert.equal(from({...beginner, skill: "R"}).skill, "R");
    assert.throws(() => from({...beginner, goal: "   "}), /Describe your goal/);
    assert.throws(() => from({...beginner, minutes: -1}), /time budget/);
    assert.equal(skillKey("  Data   Visualization "), "data visualization");
});

test("the planner adapts to level, pace and style while preserving a goal's progress", () => {
    const state = freshState();
    const plan = savePlan(state, beginner);
    const course = buildCourse(plan, []);
    assert.equal(course.modules[0].title, "Foundations");
    assert.equal(course.lessons.length, 6);
    assert.equal(course.curated, false);
    plan.completed.push("foundation");
    plan.notes.foundation = "I compared four wash swatches.";
    plan.last = "example";

    const curated = [{name: "Watercolor", principle: "A wash is diluted paint.", example: "Paint two swatches."}];
    const edited = savePlan(state, {...beginner, minutes: 120, level: "Experienced", style: "Projects"});
    assert.equal(state.plans.length, 1);
    const adapted = buildCourse(edited, curated);
    assert.equal(adapted.modules[0].title, "Set an advanced baseline");
    assert.equal(adapted.curated, true);
    assert.ok(adapted.minutes > course.minutes);
    assert.match(adapted.lessons[0].takeaway, /final project/);
    assert.match(adapted.project.goal, /Paint a postcard/);
    assert.equal(nextLesson(edited, adapted).id, "example");
    assert.equal(edited.notes.foundation, "I compared four wash swatches.");
});

test("browser data round-trips and invalid or unavailable storage falls back", () => {
    const state = freshState();
    savePlan(state, beginner);
    const storageWith = raw => ({getItem: () => raw});
    assert.deepEqual(readState(storageWith(JSON.stringify(state)), "key"), {state, writable: true});
    assert.equal(readState(storageWith("{broken"), "key").writable, false);
    assert.equal(readState(storageWith(JSON.stringify({version: 1, plans: null})), "key").writable, false);
    assert.equal(readState({getItem: () => { throw new Error("blocked"); }}, "key").writable, false);
});
