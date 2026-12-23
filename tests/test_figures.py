import xml.etree.ElementTree as ET

import pytest

from harmonifl.experiments import aggregate, summary_table
from harmonifl.figures import make_figures, reliability


def _rows():
    rows = []
    for seed, bump in ((0, 0.0), (1, 0.02)):
        bins = [[0.05 * i + 0.025, 0.05 * i + 0.025 + bump, 50] for i in range(10)]
        rows.append({"experiment": "E5 hier+SecAgg", "seed": seed, "auroc": 0.74 + bump, "worst_hospital_auroc": 0.60,
                     "cal_slope": 1.0, "brier": 0.08, "epsilon_max": None, "lr": 0.1, "reliability": bins})
        for eps, a in ((1.0, 0.64), (3.0, 0.70), (8.0, 0.72)):
            rows.append({"experiment": f"E7 patient-level DP eps={eps:g}", "seed": seed, "auroc": a + bump,
                         "worst_hospital_auroc": a - 0.1, "cal_slope": 0.9, "brier": 0.09, "epsilon_max": eps,
                         "lr": 0.5, "reliability": bins})
    return rows


def test_aggregate_mean_and_sd():
    agg = {a["experiment"]: a for a in aggregate(_rows())}
    mean, sd = agg["E5 hier+SecAgg"]["auroc"]
    assert mean == pytest.approx(0.75) and sd == pytest.approx(0.01414, abs=1e-4)
    assert any("0.750 ± 0.014" in line for line in summary_table(_rows()))


def test_figures_are_valid_svg(tmp_path):
    make_figures({"rows": _rows(), "source": "synthetic"}, tmp_path)
    for name in ("privacy_utility.svg", "arms.svg", "reliability.svg"):
        root = ET.parse(tmp_path / name).getroot()
        assert root.tag.endswith("svg")
        assert any(el.tag.endswith("title") for el in root.iter())  # hover values on marks


def test_reliability_figure_has_one_panel_per_arm_with_mean_over_seeds(tmp_path):
    make_figures({"rows": _rows(), "source": "synthetic"}, tmp_path)
    svg = "{http://www.w3.org/2000/svg}"
    panels = ET.parse(tmp_path / "reliability.svg").getroot().findall(f"{svg}g")
    assert [p.find(f"{svg}text").text for p in panels] == ["+ SecAgg", "+ DP ε=8", "+ DP ε=3", "+ DP ε=1"]
    tips = [c.find(f"{svg}title").text for c in panels[0].iter(f"{svg}circle")]
    assert len(tips) == 10  # one point per decile
    assert tips[0] == "+ SecAgg, risk bin 1 of 10: predicted 0.025, observed 0.035 ± 0.014"  # seeds 0.025, 0.045
    old = [{k: v for k, v in r.items() if k != "reliability"} for r in _rows()]  # an older results.json, without bins
    assert "no reliability data" in reliability(old, 2)
