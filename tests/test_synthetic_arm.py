import pandas as pd
import pytest

pytest.importorskip("opendp")
from harmonifl.ledger import Ledger
from harmonifl.synthetic_arm import compare, release


def test_same_splits_and_public_payload(frames, tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    rows = compare(frames, ledger, epsilon=3, rounds=2)
    assert [r["experiment"] for r in rows] == ["central", "federated", "synthetic"]
    assert all(0 <= r["auroc"] <= 1 for r in rows)
    assert rows[-1]["bytes_up"] == len(frames) * 512 * 4
    events = [e for e in ledger.entries() if e["kind"] == "synthetic_release"]
    assert len(events) == len(frames) and ledger.verify()
    assert all(e["epsilon"] == pytest.approx(3.) for e in events)
    v = next(iter(frames.values()))
    with pytest.raises(ValueError):
        release(pd.concat([v, v]), 1, 3., ledger)


def test_matched_cost_report_binds_run_and_accounts_for_both_directions(frames, tmp_path, monkeypatch):
    import json
    from pathlib import Path
    from runpy import run_path
    from harmonifl import experiments

    script = run_path(str(Path(__file__).resolve().parents[1] / "scripts/cost_report.py"))
    gates = {k: {"passed": True, "checks": [{"name": "mapping_coverage_rows", "value": .95}]} for k in frames}
    monkeypatch.setattr(experiments, "prepare", lambda *_: ([], gates, {"first": frames}, []))
    out = tmp_path / "new"
    report = script["benchmark"](out)
    data = json.loads((out / "results.json").read_text())
    events = Ledger(out / "ledger.jsonl").entries()
    assert script["render"](data, events) == report
    assert "95.00%" in report and "Refusals: 0" in report and "Always predicting survival" in report
    for row in data["rows"]:
        assert 0 <= row["accuracy"] <= 1
        assert row["bytes_total"] == row["bytes_up"] + row["bytes_down"]
        assert row["bytes_down"] == (20 * len(frames) * 16 * 8 if row["experiment"] == "federated" else 0)
    with pytest.raises(FileExistsError):
        script["benchmark"](out)
    with pytest.raises(ValueError, match="matching"):
        script["render"](data, events[:-1])
    events[0]["bytes_up"] += 1
    with pytest.raises(ValueError, match="Invalid"):
        script["render"](data, events)
