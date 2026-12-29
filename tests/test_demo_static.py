from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo" / "index.html"


def test_3d_demo_is_self_contained_and_labelled_synthetic():
    html = DEMO.read_text(encoding="utf-8")
    assert "Supply Chain Agent OS" in html
    assert "synthetic data" in html.lower()
    assert "64/64 evals" in html
    assert "http://" not in html
    assert "https://" not in html
    assert "api_key" not in html.lower()
    assert "password" not in html.lower()


def test_3d_demo_has_scenarios_agents_and_controls():
    html = DEMO.read_text(encoding="utf-8")
    for text in [
        "Normal operations",
        "coastal flood",
        "port blockade",
        "heatwave",
        "Planner",
        "Researcher",
        "Analyst",
        "Optimiser",
        "Critic",
        "Human approval",
        "Approve reroute",
        "Drag to orbit",
    ]:
        assert text in html


def test_readme_links_demo():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/demo/index.html" in readme
    assert "3D moving demo" in readme
