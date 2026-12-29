import json
from pathlib import Path

import pytest

from mutagate.cli import _render_report
from mutagate.report.dashboard import render_dashboard


@pytest.fixture
def report():
    return json.loads(Path("examples/weak_cmp_swap.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("field", ["file", "operator_id", "reason", "original", "mutated", "id"])
def test_escape(report, field):
    report["mutants"][0][field] = "</script><img src=x>"
    page = render_dashboard(report)
    assert page.count("</script>") == 1
    assert "&lt;img" in page and "<img" not in page


def test_empty(report):
    report["mutants"] = []
    assert "没有可执行" in render_dashboard(report)


def test_render(report):
    page = _render_report("dashboard", report)
    assert page == render_dashboard(report)
    assert "https://" not in page and 'class="SURVIVED"' in page
    assert page.count("<table>") == 2 and "0.0%" in page


def test_order(report):
    report["mutants"].insert(0, dict(report["mutants"][0], verdict="KILLED"))
    page = render_dashboard(report)
    assert page.index('class="SURVIVED"') < page.index('class="KILLED"')
    assert "50.0%" in page
    assert report["mutants"][0]["verdict"] == "KILLED"
