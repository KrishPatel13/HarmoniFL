"""LiRA membership inference (Carlini et al., IEEE S&P 2022), leave-one-out variant.

Train N models with the *full* federated pipeline, each on a random half of every hospital's
training patients. Each model in turn plays the target; the other N-1 are shadows. For every
patient we fit Gaussians to the logit-confidence of shadows that did / did not train on them
(global variance, which is more stable with few shadows) and score the target with the
likelihood ratio. Report AUC and TPR at low FPR, the numbers that matter for privacy.
"""
from __future__ import annotations

import numpy as np
import torch
from scipy.stats import norm
from sklearn.metrics import roc_auc_score, roc_curve

from .. import fl


def _confidence(kind: str, w: np.ndarray, X, y: np.ndarray) -> np.ndarray:
    p = np.clip(fl.predict(kind, w, X), 1e-7, 1 - 1e-7)
    py = np.where(y == 1, p, 1 - p)
    return np.log(py) - np.log(1 - py)


def tpr_at_fpr(labels: np.ndarray, scores: np.ndarray, fpr_target: float) -> float:
    fpr, tpr, _ = roc_curve(labels, scores)
    return float(tpr[np.searchsorted(fpr, fpr_target, side="right") - 1])


def run(nodes: list[fl.Node], cfg: fl.FLConfig, n_models: int = 16, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    sizes = [len(n.y["train"]) for n in nodes]
    y_all = np.concatenate([n.y["train"] for n in nodes])
    masks = rng.random((n_models, sum(sizes))) < 0.5
    conf = np.empty((n_models, sum(sizes)))
    bounds = np.cumsum([0] + sizes)
    for k in range(n_models):
        sub = [n.subset_train(masks[k, bounds[i]:bounds[i + 1]]) for i, n in enumerate(nodes)]
        res = fl.run(sub, cfg)
        X_all = np.concatenate([n.transform("train", *res.norm).numpy() for n in nodes])
        conf[k] = _confidence(cfg.model, res.weights, torch.tensor(X_all), y_all)

    scores, labels = [], []
    for k in range(n_models):
        others = np.arange(n_models) != k
        c, m = conf[others], masks[others]
        mu_in = np.nanmean(np.where(m, c, np.nan), axis=0)
        mu_out = np.nanmean(np.where(~m, c, np.nan), axis=0)
        sd_in = np.nanstd(np.where(m, c, np.nan)) + 1e-6
        sd_out = np.nanstd(np.where(~m, c, np.nan)) + 1e-6
        ok = ~np.isnan(mu_in) & ~np.isnan(mu_out)
        llr = norm.logpdf(conf[k], mu_in, sd_in) - norm.logpdf(conf[k], mu_out, sd_out)
        scores.append(llr[ok])
        labels.append(masks[k][ok])
    scores, labels = np.concatenate(scores), np.concatenate(labels)
    return {"n_models": n_models, "n_scores": int(len(scores)), "auc": float(roc_auc_score(labels, scores)),
            "tpr_at_0.1%_fpr": tpr_at_fpr(labels, scores, 0.001), "tpr_at_1%_fpr": tpr_at_fpr(labels, scores, 0.01)}
