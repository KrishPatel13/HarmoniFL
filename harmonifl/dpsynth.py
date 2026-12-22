"""Differentially private synthetic data from one hospital (experiment E12).

The "share synthetic data" alternative to federated learning: each hospital releases a DP
synthetic copy of its training patients once, and the network trains on the pooled synthetic
rows. Anything done with the synthetic rows afterwards is post-processing, so it costs no
further privacy.

Synthesizer: class-conditional one-way marginals.
- Each feature is binned on public, fixed cut points in standardised units (no data-dependent
  choices), into 5 bins.
- For each outcome class, the hospital counts patients per bin of every feature, plus the
  number of patients per class: a vector of 2 + 2 x 74 x 5 counts.
- One patient (one row: first ICU stay only) adds 1 to their class count and 1 to one bin of
  each of the 74 features, all inside their own class, so the L2 sensitivity under adding or
  removing one patient is sqrt(74 + 1).
- Gaussian noise is added with the analytic Gaussian mechanism (Balle & Wang 2018), calibrated
  to (epsilon, delta) for a single release.
- Rows are then sampled per class with each feature drawn independently from its noisy marginal
  (a naive-Bayes generator), with the value set to the bin's centre.

It ignores correlations between features. That is deliberate: it is the simplest synthesizer
with an exact privacy accounting, and a stronger one (pairwise marginals) is a follow-up.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

EDGES = np.array([-1.5, -0.5, 0.5, 1.5])       # public cut points, standardised units
CENTRES = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])  # value given to a synthetic row in each bin
N_BINS = len(CENTRES)
PSEUDO = 0.5                                     # data-independent smoothing of noisy counts


def analytic_gaussian_sigma(epsilon: float, delta: float) -> float:
    """Smallest noise std for an L2-sensitivity-1 query to be (epsilon, delta)-DP.

    Analytic Gaussian mechanism (Balle & Wang, ICML 2018, Theorem 8): the mechanism is
    (eps, delta)-DP iff  Phi(1/(2s) - eps*s) - e^eps * Phi(-1/(2s) - eps*s) <= delta.
    """
    if not (epsilon > 0 and 0 < delta < 1):
        raise ValueError("need epsilon > 0 and 0 < delta < 1")

    def achieved(s: float) -> float:
        return norm.cdf(1 / (2 * s) - epsilon * s) - math.exp(epsilon) * norm.cdf(-1 / (2 * s) - epsilon * s)

    lo, hi = 1e-4, 1.0
    while achieved(hi) > delta:
        hi *= 2
    for _ in range(200):  # bisection; achieved() decreases in s
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if achieved(mid) <= delta else (mid, hi)
    return hi


@dataclass
class SyntheticRelease:
    X: np.ndarray            # synthetic rows, standardised units (float32)
    y: np.ndarray            # synthetic outcomes (0/1)
    epsilon: float
    delta: float
    noise_multiplier: float  # noise std per unit of L2 sensitivity
    sensitivity: float
    upload_bytes: int


def release(X: np.ndarray, y: np.ndarray, epsilon: float | None, delta: float,
            rng: np.random.Generator) -> SyntheticRelease:
    """One hospital's single DP release. X: standardised training features (n x F); y: 0/1.

    epsilon=None runs the same generator with no noise: a non-private reference (simulation only).
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y).astype(int)
    if X.ndim != 2 or len(X) != len(y) or not set(np.unique(y)) <= {0, 1}:
        raise ValueError("expected an n x F feature matrix and 0/1 labels")
    n, f = X.shape
    bins = np.digitize(X, EDGES)                      # 0..4 per cell
    counts = np.zeros((2, f, N_BINS))
    np.add.at(counts, (y[:, None], np.arange(f)[None, :], bins), 1.0)
    class_n = np.bincount(y, minlength=2).astype(float)

    z = analytic_gaussian_sigma(epsilon, delta) if epsilon is not None else 0.0
    sensitivity = math.sqrt(f + 1)
    sd = z * sensitivity
    noisy_n = class_n + rng.normal(0.0, sd, 2)
    noisy = counts + rng.normal(0.0, sd, counts.shape)

    # ---- post-processing only from here on ----------------------------------------------------
    rows_per_class = np.maximum(np.rint(noisy_n), 0).astype(int)
    probs = np.maximum(noisy, 0.0) + PSEUDO
    probs /= probs.sum(axis=2, keepdims=True)
    Xs, ys = [], []
    for c in (0, 1):
        k = rows_per_class[c]
        if k == 0:
            continue
        cum = probs[c].cumsum(axis=1)                 # F x 5
        u = rng.random((k, f))
        drawn = (u[:, :, None] > cum[None, :, :]).sum(axis=2).clip(0, N_BINS - 1)
        Xs.append(CENTRES[drawn])
        ys.append(np.full(k, c))
    Xs = np.vstack(Xs).astype(np.float32) if Xs else np.zeros((0, f), np.float32)
    ys = np.concatenate(ys) if ys else np.zeros(0, int)
    return SyntheticRelease(Xs, ys, epsilon, delta, z, sensitivity,
                            upload_bytes=int(Xs.nbytes + ys.astype(np.int8).nbytes))


def fit_logreg(X: np.ndarray, y: np.ndarray, C: float = 1.0) -> np.ndarray:
    """L2-regularised logistic regression, fitted to convergence. Returns HarmoniFL's logreg layout:
    feature weights, then the intercept. E12 and its no-privacy reference both use this trainer."""
    from sklearn.linear_model import LogisticRegression

    if len(np.unique(y)) < 2:
        raise ValueError("training rows have a single class; epsilon too small for these hospitals")
    model = LogisticRegression(C=C, max_iter=2000).fit(X, y)
    return np.append(model.coef_[0], model.intercept_[0]).astype(np.float64)


def binned(X: np.ndarray) -> np.ndarray:
    """Real rows mapped to the same bin centres the synthesizer uses (no noise, no sampling)."""
    return CENTRES[np.digitize(np.asarray(X, dtype=float), EDGES)].astype(np.float32)


def fit_pooled(releases: list[SyntheticRelease], C: float = 1.0) -> np.ndarray:
    """Train one logistic regression on the pooled synthetic rows (post-processing)."""
    return fit_logreg(np.vstack([r.X for r in releases]), np.concatenate([r.y for r in releases]), C)
