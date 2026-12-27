import json
from random import Random

import duckdb
from fastapi.testclient import TestClient

from harmonifl import cli, query
from harmonifl.ledger import Ledger
from harmonifl.node_service import HospitalNode, create_app
from harmonifl.policy import Policy, CountBudget


def test_node_preserves_filters_in_response_and_ledger(network, tmp_path, monkeypatch):
    monkeypatch.setattr(query, "discrete_laplace", lambda *_: 0)
    node = HospitalNode(network[0], Policy(min_cell=1), tmp_path / "ledger")
    api = TestClient(create_app(node))
    q = {"measure": "patient_count", "group_by": [], "cohort": {"min_age": 110, "min_icu_hours": 50000}}
    assert api.post("/v1/count", json={"query": q}).json()["cells"] == []
    assert api.post("/v1/count", json={"query": {}}).json()["cells"]
    event = node.ledger.entries()[1]
    assert event["spec"]["cohort"]["min_age"] == 110
    assert event["spec"]["cohort"]["min_icu_hours"] == 50000
    for bad in ({"measure": "stays"}, {"cohort": {"first_stay_only": False}},
                {"cohort": {"min_age": "60"}}, {"cohort": {"diagnosis": "x"}},
                {"group_by": "sex"}, {"epsilon": True}, {"other": 4}, None):
        assert api.post("/v1/count", json={"query": bad}).status_code == 422
    assert len(node.ledger.entries()) == 3 and node.ledger.verify()


def test_public_grid_and_detail_levels(network, monkeypatch):
    q = query.CountQuery(group_by=("age_band", "died"), age_band_years=1)
    with duckdb.connect(network[0].db_path, read_only=True) as con:
        raw = query._cells(con, q, 1)
        assert len(raw) == (120 - 18 + 1) * 2 and 0 in raw.values()
        draws = []
        monkeypatch.setattr(query, "discrete_laplace", lambda *_: draws.append(1) or 0)
        for width, minimum, expected in [(1, 1, "exact_year"), (20, 1, "band"), (20, 9999, "suppressed")]:
            pol = Policy(min_cell=minimum, min_age_band_years=width)
            out = query.answer(con, q, pol, CountBudget(pol), Random(1))
            assert out["dimensions"]["age_band"]["level"] == expected
            assert out["suppressed_cells"] + len(out["cells"]) == len(draws)
            assert len(draws) == len(query._cells(con, q, width))
            draws.clear()


def test_cli_returns_decisions_and_separate_grids(network, tmp_path, capsys):
    from dataclasses import asdict
    net = tmp_path / "net"
    (net / "policies").mkdir(parents=True)
    (net / "registry.json").write_text(json.dumps([asdict(n) for n in network[:2]]))
    for n, width in zip(network, (10, 20)):
        hid = str(n.hospital_id)
        Policy(hospital_id=hid, min_age_band_years=width).save(net / "policies" / f"{hid}.json")
    cli.main(["query", "--network", str(net), "--min-age", "45", "--min-icu-hours", "36",
              "--age-band", "1", "--group-by", "age_band"])
    out = json.loads(capsys.readouterr().out)
    assert out["query"]["cohort"]["min_icu_hours"] == 36
    assert out["query"]["cohort"]["min_age"] == 45
    assert set(out["combined_by_age_band_width"]) == {"10y", "20y"}
    assert "not distinct patients" in out["overlap_warning"]
    assert all("cells" not in v and v["dimensions"]["age_band"]["reason"] for v in out["per_hospital"].values())
    assert Ledger(tmp_path / "ledger.jsonl").verify()
