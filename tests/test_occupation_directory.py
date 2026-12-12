import sqlite3
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.build_occupation_catalog import load_manifest, prepare_inputs, write_catalog
from modules.occupation_adapters import Record
from modules.occupation_directory import DEFAULT_CATALOG, CatalogError, OccupationDirectory

APP = Path(__file__).resolve().parents[1] / "app.py"
EXPLORER = "pages/12_Occupation_Explorer.py"
PLANNING = "pages/6_Career_Planning.py"


def test_public_index_profiles_aliases_crosswalks_and_distinct_jurisdictions():
    directory = OccupationDirectory()
    totals = directory.stats()
    assert {row["code"]: row["profiles"] for row in totals["sources"]} == {
        "esco": 3, "noc": 516, "onet": 1016, "osca": 1156,
    }
    assert totals["profiles"] == 2691
    assert totals["distinct_aliases"] > 70000
    electrician = directory.profile("osca:381231")
    assert electrician["region"] == "Australia" and electrician["licensing"]
    assert len(electrician["classification_path"]) == 4
    assert any(row["target_system"] == "ISCO-08" for row in electrician["crosswalks"])
    assert directory.profile("osca:111131")["crosswalks"][0]["relationship"] == "Partial (ABS marker p)"
    data = directory.profile("noc:21211")
    assert "machine learning engineer" in {alias.casefold() for alias in data["aliases"]}
    assert data["qualifications"] and data["region"] == "Canada"
    nurse = directory.search("registered nurse", source="onet", page_size=8)
    assert any(row.key == "onet:29-1141.00" for row in nurse.results)
    analyst = directory.search("data analyst", source="osca")
    assert analyst.results[0].title == "Data Analyst"
    assert all(row.source == "osca" for row in analyst.results)


def test_search_pagination_filters_and_typos():
    directory = OccupationDirectory()
    first = directory.search("", source="osca", page_size=5)
    last = directory.search("", source="osca", page_size=5, page=10000)
    assert (first.total, first.page, last.page, last.pages) == (1156, 1, 232, 232)
    assert first.results != last.results
    assert directory.search("", group="Technicians and Trades Workers", source="osca").total > 100
    fuzzy = directory.search("data analysst")
    assert fuzzy.approximate
    assert fuzzy.results[0].title.casefold() == "data analyst"
    assert directory.search("zzzzqxxn").total == 0
    assert directory.search('") OR(" data').page >= 1
    with pytest.raises(ValueError):
        directory.search(page_size=500)


def test_atomic_build_and_read_only_index(tmp_path):
    database = tmp_path / "occupation_catalog.sqlite3"
    manifest = load_manifest()
    rows = [Record("onet", "00-0000.00", "Test occupation", "Fictional",
                   "Classification example", "https://example.invalid", aliases=["Test role", "TEST ROLE"])]
    for _ in range(2):
        assert write_catalog(database, rows, manifest) == {"onet": 1}
        assert OccupationDirectory(database).stats()["aliases"] == 1
    before = database.read_bytes()
    with pytest.raises(sqlite3.IntegrityError):
        write_catalog(database, rows * 2, manifest)
    assert database.read_bytes() == before
    with OccupationDirectory(database)._open() as db, pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM occupation")
    other_db = tmp_path / "career.sqlite3"
    with sqlite3.connect(other_db) as db:
        db.execute("CREATE TABLE profile (private TEXT)")
    with pytest.raises(ValueError, match="not a SkillForge public catalog"):
        write_catalog(other_db, rows, manifest)


def test_unavailable_sources_and_checksum_mismatch_report_clear_errors(tmp_path):
    directory = OccupationDirectory(tmp_path / "missing.sqlite3")
    with pytest.raises(CatalogError, match="unavailable"):
        directory.search("nurse")
    bad = tmp_path / "not-a-db.sqlite3"
    bad.write_text("wrong file", encoding="utf-8")
    with pytest.raises(CatalogError, match="cannot be read"):
        OccupationDirectory(bad).stats()
    with pytest.raises(ValueError, match="Missing"):
        prepare_inputs(tmp_path, load_manifest())
    fake_source = tmp_path / "fixture.csv"
    fake_source.write_bytes(b"test")
    with pytest.raises(ValueError, match="pinned release"):
        prepare_inputs(tmp_path, {"inputs": {fake_source.name: {"size": 4, "sha256": "wrong"}}})


def control(widgets, label):
    return next(widget for widget in widgets if widget.label == label)


def open_app(page, **params):
    app = AppTest.from_file(str(APP), default_timeout=40).run()
    app.switch_page(page)
    app.query_params.update(params)
    app.run()
    assert not app.exception
    return app


def test_explorer_filters_pages_saves_and_compares_in_real_streamlit(monkeypatch):
    monkeypatch.setenv("SKILLFORGE_SESSION_ONLY", "1")
    app = open_app(EXPLORER)
    control(app.selectbox, "Source region").set_value("osca").run()
    control(app.button, "Next").click().run()
    assert any("Page 2" in item.value for item in app.caption)
    app.text_input(key="occupation_search").set_value("electrician").run()
    assert not app.exception
    table = app.dataframe[0].value
    assert set(table["Region"]) == {"Australia"}
    control(app.selectbox, "Open a profile from this page").set_value("osca:381231").run()
    assert not app.exception and any("registration or licensing" in item.value for item in app.warning)
    control(app.button, "Save occupation").click().run()
    control(app.button, "Add to comparison").click().run()
    control(app.selectbox, "Open a profile from this page").set_value("osca:381233").run()
    control(app.button, "Add to comparison").click().run()
    control(app.segmented_control, "Explorer view").set_value("Compare").run()
    assert not app.exception and len(app.dataframe[0].value) == 2
    control(app.segmented_control, "Explorer view").set_value("Saved").run()
    assert control(app.selectbox, "Saved occupation").value == "osca:381231"


def test_custom_profile_is_provisional_and_linked_to_planning(monkeypatch):
    monkeypatch.setenv("SKILLFORGE_SESSION_ONLY", "1")
    app = open_app(EXPLORER)
    control(app.segmented_control, "Explorer view").set_value("Custom occupation").run()
    control(app.text_input, "Custom occupation title").set_value("Museum Records Assistant")
    control(app.text_area, "Job description or role notes").set_value(
        "Responsibilities: Manage exhibit records.\nRequired: SQL\nPreferred: Excel"
    )
    control(app.button, "Save custom occupation").click().run()
    assert not app.exception
    assert any(item.value == "Provisional role profile" for item in app.subheader)
    skills = app.dataframe[0].value.set_index("Skill")
    assert skills.loc["SQL", "Priority in posting"] == "Required"
    assert any(link.proto.label == "Plan for this custom occupation" for link in app.get("page_link"))


def test_real_streamlit_occupation_goal_retains_authoritative_source(monkeypatch):
    monkeypatch.setenv("SKILLFORGE_SESSION_ONLY", "1")
    directory = OccupationDirectory(DEFAULT_CATALOG)
    target = directory.profile("onet:15-2051.00")
    app = open_app(PLANNING, target=target["title"], occupation=target["key"])
    control(app.button, "Save goal").click().run()
    assert not app.exception
    assert any("Occupation reference · O*NET" in item.value for item in app.caption)
    assert any(link.proto.label == "View the source profile" for link in app.get("page_link"))
    table = app.dataframe[0].value
    assert all(table["Priority"] == "Priority unspecified")
    records = app.session_state["session_career_workspace"].records("goal")
    assert records[0]["occupation_key"] == target["key"]
