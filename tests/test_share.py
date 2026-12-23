import json

from harmonifl import experiments, share


def test_shareable_summary_has_no_per_hospital_counts(tmp_path):
    out = {"network": [{"region": "Midwest"}] * 12 + [{"region": "Northeast"}] * 3,
           "dq": {"1": {"passed": True, "checks": []}, "2": {"passed": False, "checks": [
               {"name": "value_plausibility_worst_measure", "passed": False, "critical": True}]}},
           "feasibility": {"per_node": {"h001": 236}, "network_total_lower_bound": 3598},
           "rows": [{"experiment": "E5", "seed": 0, "auroc": 0.8, "auprc": 0.3, "brier": 0.08, "cal_slope": 1.0,
                     "worst_hospital_auroc": 0.7, "epsilon_max": None}]}
    (tmp_path / "results.json").write_text(json.dumps(out))
    text = share.shareable_summary(tmp_path)
    assert "Northeast: 3" in text and "236" not in text and "3,600" in text
    assert (tmp_path / "shareable_summary.md").exists()


def test_shareable_summary_and_report_have_federated_minus_central(tmp_path):
    rows = [{"experiment": name, "seed": seed, "auroc": auroc + 0.01 * seed, "auprc": 0.3, "brier": 0.08,
             "cal_slope": 1.0, "cal_in_the_large": 0.0, "ece": 0.02, "worst_hospital_auroc": 0.6,
             "epsilon_max": None, "n_test": 300}
            for seed in (0, 1) for name, auroc in (("E2 centralized", 0.80), ("E3 flat FedAvg", 0.81))]
    out = {"network": [{"region": "Midwest"}] * 12, "dq": {}, "feasibility": {"network_total_lower_bound": 3598},
           "rows": rows}
    (tmp_path / "results.json").write_text(json.dumps(out))
    line = ("| E3 flat FedAvg | 2 | +0.010 ± 0.000 | +0.000 ± 0.000 | +0.000 ± 0.000 | +0.00 ± 0.00 | +0.00 ± 0.00 | "
            "+0.000 ± 0.000 | +0.000 ± 0.000 |")
    assert line in share.shareable_summary(tmp_path).splitlines()
    assert line in experiments.report(out).splitlines()
