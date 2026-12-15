"""Gradient-inversion probe: what can an aggregator reconstruct from what it sees?

For a model whose first layer is Linear with bias, a single example's gradient satisfies
dL/dW1[j] = delta_j * x and dL/db1[j] = delta_j, so x = dL/dW1[j] / dL/db1[j] exactly
(Phong et al. 2017; Zhu et al. 2019 for the general attack). We apply this analytic attack to
(A) one patient's gradient, (B) a hospital's whole local update, (C) a regional SecAgg sum and
(D) one patient's gradient after DP clipping and noise, and report how close the
reconstruction gets to a real record (cosine similarity to the best-matching patient).
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn
from torch.nn.utils import parameters_to_vector, vector_to_parameters

from .. import fl


def reconstruct(update: np.ndarray, kind: str, d: int) -> np.ndarray:
    if kind == "logreg":
        return update[:d] / update[d]
    hidden = 64
    W1, b1 = update[:hidden * d].reshape(hidden, d), update[hidden * d:hidden * d + hidden]
    j = int(np.argmax(np.abs(b1)))
    return W1[j] / b1[j]


def _best_cosine(x_hat: np.ndarray, X: np.ndarray) -> float:
    sims = X @ x_hat / (np.linalg.norm(X, axis=1) * np.linalg.norm(x_hat) + 1e-12)
    return float(np.max(sims))


def _example_grad(kind: str, w: np.ndarray, x: torch.Tensor, y: torch.Tensor) -> np.ndarray:
    model = fl.make_model(kind, x.shape[-1])
    vector_to_parameters(torch.tensor(w, dtype=torch.float32), model.parameters())
    loss = nn.functional.binary_cross_entropy_with_logits(model(x[None]).squeeze(), y)
    grads = torch.autograd.grad(loss, list(model.parameters()))
    return parameters_to_vector(grads).numpy().astype(np.float64)


def probe(nodes: list[fl.Node], cfg: fl.FLConfig, region: list[fl.Node], w: np.ndarray,
          sigma: float = 1.0, max_grad_norm: float = 1.0, seed: int = 0) -> dict:
    """Nodes must already be normalised (e.g. after fl.run). `region` = one SecAgg group."""
    rng = np.random.default_rng(seed)
    node = region[0]
    X, y = node.X["train"], torch.tensor(node.y["train"])
    d = X.shape[1]
    i = int(rng.integers(len(y)))
    g = _example_grad(cfg.model, w, X[i], y[i])
    x_true = X[i].numpy()
    out = {"A_single_patient_gradient": _best_cosine(reconstruct(g, cfg.model, d), x_true[None])}

    updates = {n.id: (fl.local_train(n, w, cfg, round_seed=seed) - w) * n.n() for n in region}
    out["B_one_hospital_update"] = _best_cosine(reconstruct(updates[node.id], cfg.model, d), X.numpy())
    total = sum(updates.values())
    X_region = np.concatenate([n.X["train"].numpy() for n in region])
    out["C_regional_secagg_sum"] = _best_cosine(reconstruct(total, cfg.model, d), X_region)

    g_clip = g * min(1.0, max_grad_norm / (np.linalg.norm(g) + 1e-12))
    g_dp = g_clip + rng.normal(0, sigma * max_grad_norm, g.shape)
    out["D_single_patient_gradient_with_dp"] = _best_cosine(reconstruct(g_dp, cfg.model, d), x_true[None])
    out["baseline_random_direction_vs_hospital"] = _best_cosine(rng.normal(size=d), X.numpy())
    out["note"] = "cosine similarity of the reconstruction to the best-matching real record (1.0 = exact)"
    return out
