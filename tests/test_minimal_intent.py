import itertools
import json

import pytest

from harmonifl.intent import network_preview, suggest
from harmonifl.ledger import Ledger
from harmonifl.policy import Policy


@pytest.mark.parametrize("prefix", ["How many patients", "Number of patients", "Patient count", "Count ICU patients"])
@pytest.mark.parametrize("suffix,dims", [
    ("", []), (" by sex", ["sex"]), (" by age", ["age_band"]),
    (" by survival status", ["died"]), (" by age and sex", ["age_band", "sex"]),
    (" by age group and mortality", ["age_band", "died"]),
    (" by sex and survival status", ["sex", "died"]),
    (" by age group and sex and mortality", ["age_band", "sex", "died"]),
])
def test_minimum_grouping(prefix, suffix, dims):
    plan = suggest(prefix + suffix + "?", Policy())
    assert plan["decision"] == "preview" and plan["requires_confirmation"]
    assert plan["query"]["group_by"] == dims
    assert set(plan["omitted_dimensions"]) == {"age_band", "sex", "died"} - set(dims)


def test_widest_sufficient_option_and_no_implicit_exact_ages():
    for floor, pair in itertools.product((1, 5, 10, 20), ((1, 5), (20, 10), (5, 10))):
        question = f"count patients by {pair[0]} or {pair[1]}-year age bands"
        plan = suggest(question, Policy(min_age_band_years=floor))
        if max(pair) < floor:
            assert plan["decision"] == "clarify" and "query" not in plan
        else:
            assert plan["query"]["age_band_years"] == max(pair)
    exact = Policy(min_age_band_years=1)
    assert suggest("count patients by age group", exact)["query"]["age_band_years"] == 10
    assert suggest("count patients by exact age", exact)["query"]["age_band_years"] == 1


@pytest.mark.parametrize("question", [
    "count patients by age without sex", "count patients by age and age", "count patients by 0-year age bands",
    "count patients by 121-year age bands", "count patients by sex or age", "count patients by sex by age",
    "count patients by mortality in the ICU", "count patients who died", "count patients by 5-year age groups over 60",
    "count patients by age and discharge date", "count patients by age and", "count patients in the last 30 days",
])
def test_never_drop_a_restriction(question):
    assert suggest(question, Policy())["decision"] == "clarify"


def test_conflicting_site_keeps_request_pending_without_spending(tmp_path):
    net = tmp_path / "network"
    (net / "policies").mkdir(parents=True)
    rows = []
    for i, width in enumerate([5, 20], 1):
        rows.append(dict(hospital_id=i, region="A", teaching=False, beds="", source_format="eicu",
                         db_path=str(tmp_path / "absent.duckdb")))
        Policy(hospital_id=str(i), min_age_band_years=width).save(net / "policies" / f"{i}.json")
    (net / "registry.json").write_text(json.dumps(rows))
    ledger = Ledger(tmp_path / "ledger.jsonl")
    ledger.append("dp_count", node="h001", epsilon=.1)
    before = ledger.path.read_bytes()
    plan = network_preview("count patients by 10-year age bands", net)
    assert plan["decision"] == "clarify" and "query" not in plan
    plan = network_preview("count patients by 10 or 20-year age bands", net)
    assert plan["eligible_sites"] == 2 and plan["query"]["age_band_years"] == 20
    assert ledger.path.read_bytes() == before and not (tmp_path / "absent.duckdb").exists()
