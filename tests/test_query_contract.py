import json
from random import Random

import duckdb
from fastapi.testclient import TestClient

from harmonifl import cli, query
from harmonifl.cohort import CohortSpec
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
        assert len(raw) == (90 - 18 + 1) * 2 and 0 in raw.values()
        draws = []
        monkeypatch.setattr(query, "discrete_laplace", lambda *_: draws.append(1) or 0)
        for width, minimum, expected in [(1, 1, "exact_year"), (20, 1, "band"), (20, 9999, "suppressed")]:
            pol = Policy(min_cell=minimum, min_age_band_years=width)
            out = query.answer(con, q, pol, CountBudget(pol), Random(1))
            assert out["dimensions"]["age_band"]["level"] == expected
            assert out["suppressed_cells"] + len(out["cells"]) == len(draws)
            assert len(draws) == len(query._cells(con, q, width))
            draws.clear()


def test_last_age_band_is_open_and_keeps_everyone(network, monkeypatch):
    monkeypatch.setattr(query, "discrete_laplace", lambda *_: 0)
    pol = Policy(min_cell=1, min_age_band_years=1)
    with duckdb.connect(network[0].db_path, read_only=True) as con:
        def ask(**spec):
            return query.answer(con, query.CountQuery(**spec), pol, CountBudget(pol), Random(1))["cells"]

        everyone = ask(group_by=())[0]["count"]
        for width, last in ((1, "90+"), (5, "90+"), (10, "90+"), (20, "80+"), (65, "65+")):
            cells = {c["age_band"]: c["count"] for c in ask(group_by=("age_band",), age_band_years=width)}
            assert cells[last] > 0 and sum(cells.values()) == everyone
            assert all(int(band.rstrip("+").split("-")[0]) <= 90 for band in cells)
        oldest = query.CountQuery(group_by=("age_band",), age_band_years=1, cohort=CohortSpec(min_age=95))
        assert list(query._cells(con, oldest, 1)) == [(90,)]  # a later start still gets the open band


def test_too_detailed_compares_patients_per_cell_with_the_hiding_limit_and_the_noise():
    def table(patients, hidden=1, shown=1, min_cell=11, epsilon=0.1):
        return {"cells": [{"count": patients // shown}] * shown, "suppressed_cells": hidden,
                "min_cell": min_cell, "epsilon": epsilon}

    assert query.too_detailed([table(65)]) and not query.too_detailed([table(66)])  # 2 cells of 33
    assert query.too_detailed([table(599, epsilon=0.01)]) and not query.too_detailed([table(600, epsilon=0.01)])
    assert not query.too_detailed([table(12, hidden=0)])                            # one total
    assert query.too_detailed([{**table(0), "cells": [], "suppressed_cells": 2}])   # everything hidden
    assert not query.too_detailed([table(40), table(92)]) and not query.too_detailed([])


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
    assert "detail_warning" in out and all("too_detailed" in v for v in out["per_hospital"].values())
    assert all("cells" not in v and v["dimensions"]["age_band"]["reason"] for v in out["per_hospital"].values())
    assert Ledger(tmp_path / "ledger.jsonl").verify()
