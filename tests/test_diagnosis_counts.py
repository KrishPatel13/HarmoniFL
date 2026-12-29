"""Counts by diagnosis, checked against counts taken from the synthetic source tables in another way."""
import json
import random
from dataclasses import asdict

import duckdb
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from harmonifl import cli, query, synth
from harmonifl.adapters import eicu
from harmonifl.ledger import Ledger
from harmonifl.network import build_network
from harmonifl.node_service import HospitalNode, create_app
from harmonifl.omop import create_node_db, insert, load_source_to_concept_map
from harmonifl.policy import CountBudget, Policy, PolicyRefusal
from harmonifl.vocab import Vocabulary

SEPSIS = ("cardiovascular|shock / hypotension|sepsis", "cardiovascular|shock / hypotension|septic shock")
OPEN = Policy(min_cell=1, min_age_band_years=1)


@pytest.fixture
def exact(monkeypatch):
    monkeypatch.setattr(query, "discrete_laplace", lambda *_: 0)


@pytest.fixture(scope="module")
def cohort(tables):
    """Each patient's first ICU stay, if it is in the cohort, with every diagnosis recorded in it."""
    p = tables["patient"].copy()
    p["years"] = pd.to_numeric(p.age.replace("> 89", "90"))
    p = p.sort_values(["hospitaldischargeyear", "patienthealthsystemstayid"])
    first = p.groupby(["hospitalid", "uniquepid"]).head(1)
    first = first[(first.years >= 18) & (first.unitdischargeoffset >= 24 * 60)].copy()
    headings = tables["diagnosis"].groupby("patientunitstayid").diagnosisstring.agg(set)
    first["headings"] = [headings.get(stay, set()) for stay in first.patientunitstayid]
    first["sepsis"] = [bool(h & set(SEPSIS)) for h in first.headings]
    first["died"] = (first.hospitaldischargestatus == "Expired").astype(int)
    return first


def ask(info, **spec):
    with duckdb.connect(info.db_path, read_only=True) as con:
        return query.answer(con, query.CountQuery(**spec), OPEN, CountBudget(OPEN), random.Random(0))["cells"]


def test_split_and_filter_match_the_source_tables(network, cohort, exact):
    for info in network:
        site = cohort[cohort.hospitalid == info.hospital_id]
        cells = ask(info, group_by=("diagnosis", "died"), diagnosis="sepsis")
        expected = [{"diagnosis": "sepsis recorded" if sepsis else "no sepsis recorded", "died": died,
                     "count": int(((site.sepsis == sepsis) & (site.died == died)).sum())}
                    for sepsis in (True, False) for died in (0, 1)]
        assert cells == [c for c in expected if c["count"]], info
        assert ask(info, group_by=("died",), diagnosis="sepsis") == [
            {"died": c["died"], "count": c["count"]} for c in cells if c["diagnosis"] == "sepsis recorded"]
        assert ask(info, group_by=(), diagnosis="sepsis") == [{"count": int(site.sepsis.sum())}]
        assert ask(info, group_by=(), diagnosis="any") == [{"count": int((site.headings.map(len) > 0).sum())}]
        assert ask(info, group_by=("diagnosis",), diagnosis="any")[1]["diagnosis"] == "no diagnosis recorded"


def test_only_the_first_icu_stay_counts(network, tables, cohort, exact):
    later = tables["diagnosis"][~tables["diagnosis"].patientunitstayid.isin(cohort.patientunitstayid)]
    later = later[later.diagnosisstring.isin(SEPSIS)].merge(tables["patient"], on="patientunitstayid").uniquepid
    clear = cohort[~cohort.sepsis & cohort.uniquepid.isin(later)]
    assert len(clear) > 3  # patients whose sepsis was recorded in a later stay, or in one that isn't in the cohort
    counted = sum(c["count"] for i in network for c in ask(i, group_by=(), diagnosis="sepsis"))
    assert counted == cohort.sepsis.sum()


def test_other_filters_still_apply(network, cohort, exact):
    site = cohort[(cohort.hospitalid == network[0].hospital_id) & cohort.sepsis & (cohort.years >= 60)]
    got = ask(network[0], group_by=("age_band", "sex"), age_band_years=20, diagnosis="sepsis",
              cohort=query.CohortSpec(min_age=60))
    assert sum(c["count"] for c in got) == len(site) > 0
    assert sum(c["count"] for c in got if c["sex"] == "male") == (site.gender == "Male").sum()


def test_counts_find_the_diagnosis_under_its_standard_id(tables, tmp_path, exact):
    vocab = Vocabulary()
    vocab.ids[("SNOMED", "91302008")] = 132797  # what loading Athena does
    stcm = load_source_to_concept_map(vocab)
    con = create_node_db(tmp_path / "node.duckdb", vocab, stcm)
    insert(con, eicu.to_omop(synth.split_by_hospital(tables)[1], vocab, stcm))
    q = query.CountQuery(group_by=(), diagnosis="sepsis")
    assert query.answer(con, q, OPEN, CountBudget(OPEN), random.Random(0))["cells"][0]["count"] > 0
    con.close()


def test_a_hospital_can_allow_counts_but_not_by_diagnosis(network, tmp_path):
    dbs = {str(i.hospital_id): i.db_path for i in network}
    before = ("dq_summary", "counts", "stats", "masked_updates", "model")  # a policy file from before diagnoses
    policies = {h: Policy(hospital_id=h, allowed_outputs=before) if h == "1" else Policy(hospital_id=h) for h in dbs}
    budgets = {h: CountBudget(p) for h, p in policies.items()}
    ledger = Ledger(tmp_path / "ledger")
    q = query.CountQuery(group_by=("died",), diagnosis="sepsis")
    out = query.federated_counts(dbs, q, policies, budgets, ledger)
    assert [(r["hospital"], r["rule"], r["reason"]) for r in out["refusals"]] == [
        ("1", "allowed_outputs", "release of 'diagnosis_counts' is not allowed")]
    assert budgets["1"].spent == 0 and budgets["2"].spent == 0.1  # a refusal costs nothing
    assert "may still have had it" in out["diagnosis_warning"]
    assert {e["spec"]["diagnosis"] for e in ledger.entries() if e["kind"] == "dp_count"} == {"sepsis"}
    plain = query.federated_counts(dbs, query.CountQuery(group_by=("died",)), policies, budgets, ledger)
    assert not plain["refusals"] and plain["diagnosis_warning"] is None and "diagnosis" not in plain["query"]
    no_counts = Policy(allowed_outputs=("diagnosis_counts",))
    with duckdb.connect(dbs["1"], read_only=True) as con, pytest.raises(PolicyRefusal, match="release of 'counts'"):
        query.answer(con, query.CountQuery(diagnosis="sepsis"), no_counts, CountBudget(no_counts), random.Random(0))


def test_a_hospital_without_diagnoses_says_so(tmp_path):
    small = synth.generate(synth.SynthConfig(regions={"Midwest": 2}, n_unknown_region=0, stays_per_hospital=(40, 50)))
    del small["diagnosis"]
    dbs = {str(i.hospital_id): i.db_path for i in build_network(small, tmp_path / "net")}
    policies = {h: Policy(hospital_id=h) for h in dbs}
    budgets = {h: CountBudget(p) for h, p in policies.items()}
    out = query.federated_counts(dbs, query.CountQuery(diagnosis="stroke"), policies, budgets,
                                 Ledger(tmp_path / "ledger"))
    assert not out["per_hospital"] and {r["rule"] for r in out["refusals"]} == {"no_diagnoses"}
    assert not any(b.spent for b in budgets.values())


@pytest.mark.parametrize("spec", [{"diagnosis": "septic shock"}, {"diagnosis": ["sepsis"]}, {"diagnosis": ""},
                                  {"diagnosis": 38}, {"group_by": ["diagnosis"]}])
def test_unknown_diagnoses_are_rejected(spec):
    with pytest.raises(ValueError):
        query.CountQuery.from_dict(spec)


def test_nodes_and_the_command_line_count_by_diagnosis(network, tmp_path, capsys, monkeypatch):
    spec = query.CountQuery(group_by=("diagnosis",), diagnosis="diabetes").to_dict()
    assert query.CountQuery.from_dict(json.loads(json.dumps(spec))).to_dict() == spec
    node = HospitalNode(network[0], Policy(hospital_id=str(network[0].hospital_id)), tmp_path / "node-ledger")
    api = TestClient(create_app(node))
    reply = api.post("/v1/count", json={"query": spec}).json()
    assert {c["diagnosis"] for c in reply["cells"]} <= {"diabetes recorded", "no diabetes recorded"} and reply["cells"]
    assert node.ledger.entries()[-1]["spec"]["diagnosis"] == "diabetes"
    assert api.post("/v1/count", json={"query": {"diagnosis": "gout"}}).status_code == 422

    net = tmp_path / "net"
    net.mkdir()
    (net / "registry.json").write_text(json.dumps([asdict(n) for n in network]))
    cli.main(["query", "--network", str(net), "--diagnosis", "copd", "--group-by", "diagnosis,died"])
    out = json.loads(capsys.readouterr().out)
    cells = out["combined_by_age_band_width"]["no_age_band"]
    assert {c["diagnosis"] for c in cells} == {"COPD recorded", "no COPD recorded"}
    assert out["query"]["diagnosis"] == "copd" and out["diagnosis_warning"]
    with pytest.raises(SystemExit):
        cli.main(["query", "--network", str(net), "--group-by", "diagnosis"])
