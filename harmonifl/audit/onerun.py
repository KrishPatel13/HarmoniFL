"""Privacy auditing with one training run (Steinke, Nasr & Jagielski, NeurIPS 2023).

Insert m canaries into one hospital, each independently included with probability 1/2. Train
once. Guess membership for the canaries the model is most / least confident about; the
number of correct guesses gives a statistical *lower bound* on epsilon.

If the lower bound exceeds the claimed epsilon, the DP implementation is broken. Running it
with noise switched off must give a large lower bound; otherwise the auditor itself is too
weak to catch anything (the no-noise regression test).

The bound is for (epsilon, delta)-DP, the guarantee DP-SGD claims (the paper's Corollary 5.4):
with delta > 0 a mechanism may give more correct guesses than the pure-DP binomial allows.
"""
from __future__ import annotations

import numpy as np
import torch
from scipy.stats import binom

from .. import fl


def p_value(correct: int, guesses: int, canaries: int, eps: float, delta: float) -> float:
    """Upper bound on P[at least `correct` right] if the mechanism is (eps, delta)-DP.

    f(v) = P[Binomial(guesses, e^eps / (1 + e^eps)) >= v], plus
    2 * canaries * delta * max over i in 1..canaries of (f(correct - i) - f(correct)) / i.
    f is 1 for v <= 0, so the terms with i > correct are smaller than the one at i = correct.
    """
    f = binom.sf(correct - 1 - np.arange(correct + 1), guesses, 1 / (1 + np.exp(-eps)))  # f(correct - i)
    if delta == 0 or correct == 0:
        return float(f[0])
    return float(f[0] + 2 * canaries * delta * np.max((f[1:] - f[0]) / np.arange(1, correct + 1)))


def eps_lower_bound(correct: int, guesses: int, canaries: int = 0, delta: float = 0.0,
                    beta: float = 0.05) -> float:
    """Largest eps that the observed number of correct guesses rejects at confidence 1-beta."""
    def p(eps: float) -> float:
        return p_value(correct, guesses, canaries, eps, delta)
    if guesses == 0 or p(0.0) > beta:
        return 0.0
    lo, hi = 0.0, 50.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if p(mid) <= beta else (lo, mid)
    return lo


def make_canaries(m: int, d: int, rng: np.random.Generator, magnitude: float = 1.0):
    """Random +/-magnitude in every feature (z-scores, so about a patient's scale), all labelled
    with the rare class (death), so an unseen canary gets a low score and a memorised one stands
    out. Canaries of +/-4 were further from the patients and memorised less (docs/09)."""
    return rng.choice([-magnitude, magnitude], (m, d)), np.ones(m)


def run(nodes: list[fl.Node], cfg: fl.FLConfig, m: int = 250, guesses: int = 100, seed: int = 0) -> dict:
    """Audit the DP-SGD mechanism where the guarantee lives: inside one hospital.

    The audited release is the hospital's own trained model (cfg.mode should be "local"); the
    federated global model is a post-processing of such releases, so it can only leak less.
    """
    rng = np.random.default_rng(seed)
    target = max(nodes, key=lambda n: n.n())
    d = target.raw["train"].shape[1]
    X, y = make_canaries(m, d, rng)
    included = rng.random(m) < 0.5
    y_train = target.y["train"]
    target.add_canaries(X[included], y[included])
    try:
        res = fl.run([target], cfg)
    finally:
        target.canary_X, target.y["train"] = None, y_train
    w = res.local_weights[target.id] if cfg.mode == "local" else res.weights
    model = fl.make_model(cfg.model, d)
    torch.nn.utils.vector_to_parameters(torch.tensor(w, dtype=torch.float32), model.parameters())
    with torch.no_grad():  # raw logit: probabilities saturate and would tie at the clip value
        score = model(torch.tensor(X, dtype=torch.float32)).squeeze(-1).numpy()
    order = np.argsort(score)
    half = guesses // 2
    correct = int(included[order[-half:]].sum() + (~included[order[:half]]).sum())
    claimed = res.epsilons.get(target.id, float("inf"))
    delta = cfg.dp.delta if cfg.dp is not None else 0.0
    lb = eps_lower_bound(correct, 2 * half, m, delta)
    return {"target_node": target.id, "canaries": m, "guesses": 2 * half, "correct": correct,
            "delta": delta, "eps_lower_bound": round(lb, 3), "claimed_epsilon": claimed,
            "violation": bool(lb > claimed)}
