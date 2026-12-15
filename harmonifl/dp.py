"""Patient-level DP-SGD inside each hospital (Opacus) and its accounting.

The unit of privacy is the patient: the cohort keeps one ICU stay per patient, so Opacus'
per-example clipping and noise is per-patient. (With `first_stay_only=False` it is only
record-level; a patient with k stays then gets a weaker, group-privacy guarantee.)
Accounting uses the RDP accountant over (noise multiplier, Poisson sampling rate, steps).
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

from opacus.accountants import RDPAccountant
from opacus.accountants.utils import get_noise_multiplier


@dataclass(frozen=True)
class DPConfig:
    epsilon: float = 3.0           # target, per hospital, for the whole training run
    delta: float = 1e-5
    max_grad_norm: float = 1.0
    noise_multiplier: float | None = None  # set to force sigma (e.g. 0.0 for the no-noise audit test)


def steps_per_epoch(n: int, batch_size: int) -> int:
    return math.ceil(n / batch_size)


def sample_rate(n: int, batch_size: int) -> float:
    """Opacus' Poisson rate when wrapping a DataLoader: 1 / len(data_loader)."""
    return 1.0 / steps_per_epoch(n, batch_size)


def noise_for_target(cfg: DPConfig, q: float, steps: int) -> float:
    if cfg.noise_multiplier is not None:
        return cfg.noise_multiplier
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(get_noise_multiplier(target_epsilon=cfg.epsilon, target_delta=cfg.delta,
                                          sample_rate=q, steps=steps, accountant="rdp"))


def epsilon_spent(sigma: float, q: float, steps: int, delta: float) -> float:
    if steps == 0:
        return 0.0
    if sigma == 0:
        return float("inf")
    acc = RDPAccountant()
    acc.history = [(sigma, q, steps)]
    return float(acc.get_epsilon(delta))
