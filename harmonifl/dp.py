"""Patient-level DP-SGD inside each hospital (Opacus) and its accounting.

The unit of privacy is the patient: the cohort keeps one ICU stay per patient, so Opacus'
per-example clipping and noise is per-patient. (With `first_stay_only=False` it is only
record-level; a patient with k stays then gets a weaker, group-privacy guarantee.)
Accounting uses the RDP accountant over (noise multiplier, Poisson sampling rate, steps).
"""
from __future__ import annotations

import math
import secrets
import warnings
from dataclasses import dataclass

import numpy as np
import torch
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


# torch's CPU generator state (`torch.get_rng_state()`, 5,056 bytes): a Mersenne Twister's 624 32-bit words,
# each kept in 8 bytes, the counters saying where its next output comes from, and flags for cached normal samples
_TORCH_STATE = np.dtype({"names": ["seed", "left", "seeded", "next", "words", "normal_valid", "float_normal_valid"],
                         "formats": ["u8", "i4", "i4", "u8", ("u8", 624), "i4", "u1"],
                         "offsets": [0, 8, 12, 16, 24, 5040, 5052], "itemsize": 5056})


def seed_torch_from_os() -> None:
    """Give torch's default generator, which Opacus uses for Poisson sampling and noise, a whole new state from
    the operating system: all 624 words of its Mersenne Twister, 19,968 bits.

    `torch.manual_seed` keeps only 32 bits of any seed, so someone who saw one hospital's update and knew its
    other patients could try all 2**32 seeds; a state drawn in full can't be searched. As after seeding, the
    generator mixes the words before its first output, and no cached normal sample survives from before.
    """
    state = torch.get_rng_state().numpy().copy()
    s = state.view(_TORCH_STATE)
    s["words"][0] = np.frombuffer(secrets.token_bytes(4 * 624), np.uint32)
    s["seed"], s["left"], s["seeded"], s["next"], s["normal_valid"], s["float_normal_valid"] = 0, 1, 1, 0, 0, 0
    torch.set_rng_state(torch.from_numpy(state))
