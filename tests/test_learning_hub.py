from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_home_links_to_the_learning_hub():
    app = AppTest.from_file(str(APP), default_timeout=45).run()

    assert not app.exception
    assert any(link.proto.label == "Explore Learning Hub" for link in app.get("page_link"))

    app.switch_page("pages/4_Learning_Hub.py").run()

    assert not app.exception
    components = app.get("bidi_component")
    assert len(components) == 1
    assert b"sql-retail-v1" in components[0].proto.SerializeToString()
