import numpy as np
from sklearn.metrics import roc_auc_score

from harmonifl import calstudy, synth
from harmonifl.metrics import calibration_in_the_large


def _patients(n, seed=0):
    rng = np.random.default_rng(seed)
    z = rng.normal(-2, 1.2, n)
    return z, (rng.random(n) < 1 / (1 + np.exp(-z))).astype(float)


def test_site_fit_undoes_a_known_distortion_and_never_changes_the_order():
    z, y = _patients(20_000)
    distorted = 3 * z + 1.5  # too extreme and shifted: the inverse is a = 1/3, c = -0.5
    a, c = calstudy.fit_site(distorted, y, slope=True)
    assert abs(a - 1 / 3) < 0.03 and abs(c + 0.5) < 0.08
    assert abs(calstudy.log_loss(y, a * distorted + c) - calstudy.log_loss(y, z)) < 1e-3
    assert roc_auc_score(y, a * distorted + c) == roc_auc_score(y, distorted)


def test_a_tiny_hospital_stays_near_the_shared_model():
    z, _ = _patients(8)
    a, c = calstudy.fit_site(z, np.zeros(8), slope=True)  # no deaths: an unpenalised fit would run to -infinity
    assert abs(c) < 1.5 and 0 < a < 2


def test_analyse_pairs_hospitals_and_separates_repairable_from_not():
    arms = {calstudy.LOCAL: 0.0, calstudy.NO_DP: 0.0, "federated, eps=1": 0.1}
    rows = [{"arm": a, "mode": m, "seed": 0, "hospital": h, "auroc": 0.8 - cost,
             "log_loss": base + (cost if m in ("raw", "shared") else 0), "abs_citl": 0.1}
            for a, cost in arms.items() for m in calstudy.MODES for h, base in (("h1", 0.2), ("h2", 0.9))]
    pooled = [{"arm": a, "mode": m, "slope": 1.0, "citl": 0.0} for a in arms for m in calstudy.MODES]
    cost = calstudy.analyse(rows, pooled, ["h1"])["costs"][0]
    assert np.allclose(cost["log_loss_cost raw"], 0.1) and np.allclose(cost["log_loss_cost site"], 0)
    assert np.allclose(cost["auroc_cost"], -0.1)


def test_study_runs_and_its_shareable_output_names_no_hospital(tmp_path):
    cfg = synth.SynthConfig(regions={"Midwest": 3, "South": 3}, n_unknown_region=0, stays_per_hospital=(150, 250))
    out = calstudy.run(tmp_path, cfg, seeds=(0,), epsilons=(3.0,))
    by = {(r["arm"], r["mode"]): r for r in out["table"]}
    for arm in (calstudy.NO_DP, "federated, eps=3"):  # within-hospital AUROC is the same however it is recalibrated
        assert len({round(by[arm, m]["auroc"], 6) for m in calstudy.MODES}) == 1
    assert '"h0' not in (tmp_path / "calibration_study.json").read_text()
    assert "| h0" not in (tmp_path / "calibration_study.md").read_text()


def test_calibration_in_the_large_converges_from_a_badly_calibrated_model():
    z, y = _patients(3_000)
    for shift in (-9.0, 9.0):  # plain Newton overshot from here and returned values in the millions
        assert abs(calibration_in_the_large(y, 1 / (1 + np.exp(-(z + shift)))) + shift) < 0.3
