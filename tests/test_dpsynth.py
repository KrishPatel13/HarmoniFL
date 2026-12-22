import math

import numpy as np
import pytest
from scipy.stats import norm

from harmonifl import dpsynth, experiments
from harmonifl.ledger import Ledger


def _achieved_delta(eps, s):
    return norm.cdf(1 / (2 * s) - eps * s) - math.exp(eps) * norm.cdf(-1 / (2 * s) - eps * s)


@pytest.mark.parametrize("eps", [0.5, 1.0, 3.0, 8.0])
def test_analytic_gaussian_calibration_is_tight(eps):
    s = dpsynth.analytic_gaussian_sigma(eps, 1e-5)
    assert _achieved_delta(eps, s) <= 1e-5 < _achieved_delta(eps, s * 0.99)
    if eps < 1:  # never noisier than the classic bound where that bound is valid
        assert s <= math.sqrt(2 * math.log(1.25 / 1e-5)) / eps


def test_release_shape_determinism_and_post_processing():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 74))
    y = (X[:, 0] + rng.normal(size=400) > 1.2).astype(int)
    a = dpsynth.release(X, y, 3.0, 1e-5, np.random.default_rng(1))
    b = dpsynth.release(X, y, 3.0, 1e-5, np.random.default_rng(1))
    np.testing.assert_array_equal(a.X, b.X)
    assert a.X.shape[1] == 74 and len(a.X) == len(a.y) and set(np.unique(a.X)) <= set(dpsynth.CENTRES)
    assert a.sensitivity == pytest.approx(math.sqrt(75)) and a.upload_bytes == a.X.nbytes + len(a.y)
    assert abs(len(a.y) - 400) < 6 * a.noise_multiplier * a.sensitivity  # noisy total, not the exact one


def test_one_patient_changes_counts_by_the_stated_sensitivity():
    rng = np.random.default_rng(2)
    X = rng.normal(size=(50, 74))
    y = rng.integers(0, 2, 50)

    def counts(X, y):
        c = np.zeros((2, 74, dpsynth.N_BINS))
        np.add.at(c, (y[:, None], np.arange(74)[None, :], np.digitize(X, dpsynth.EDGES)), 1.0)
        return np.concatenate([np.bincount(y, minlength=2), c.ravel()])

    diff = counts(X, y) - counts(X[1:], y[1:])
    assert np.linalg.norm(diff) == pytest.approx(math.sqrt(75))


def test_signal_survives_a_large_epsilon():
    rng = np.random.default_rng(3)
    X = rng.normal(size=(3000, 74))
    y = (X[:, 0] > 1.0).astype(int)
    w_hi = dpsynth.fit_pooled([dpsynth.release(X, y, 50.0, 1e-5, np.random.default_rng(4))])
    assert w_hi[0] > 0.5 and abs(w_hi[0]) > 5 * np.abs(w_hi[1:74]).mean()


def test_e12_runs_and_logs_one_release_per_hospital(network, frames, tmp_path):
    ledger = Ledger(tmp_path / "l.jsonl")
    rows = experiments.run_e12(network, frames, ledger, epsilons=(3.0,), seeds=(0,))
    assert len(rows) == 4 and rows[3]["epsilon_max"] == 3.0 and 0 <= rows[3]["auroc"] <= 1
    rel = [e for e in ledger.entries() if e["kind"] == "synthetic_release"]
    assert len(rel) == len(network) and all(e["epsilon"] == 3.0 for e in rel)
    assert "synthetic-data release" in ledger.privacy_statement() and ledger.verify()


def test_e12_reference_arm_uses_the_same_trainer_without_privacy(network, frames, tmp_path):
    rows = experiments.run_e12(network, frames, Ledger(tmp_path / "l.jsonl"), epsilons=(8.0,), seeds=(0,))
    ref, ref_binned, ref_gen, syn = rows
    assert "no noise" in ref_gen["experiment"] and ref_gen["epsilon_max"] is None
    assert ref["experiment"].startswith("E12 reference") and ref["epsilon_max"] is None
    assert "binned" in ref_binned["experiment"] and ref_binned["epsilon_max"] is None
    assert syn["epsilon_max"] == 8.0
