import secrets

import numpy as np
import pytest
import torch
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from harmonifl import dp as dpmod
from harmonifl import fl
from harmonifl.audit import inversion, onerun
from harmonifl.ledger import Ledger
from harmonifl.secagg import (Client, ThinGroupError, decode, encode, pairwise_masks, secure_sum, self_mask,
                              shamir_combine)


def test_secagg_sum_is_exact_and_masks_hide_inputs():
    rng = np.random.default_rng(0)
    xs = {f"h{i}": rng.normal(0, 100, 500) for i in range(5)}
    total, masked = secure_sum(xs, b"ctx", min_k=3, return_masked=True)
    np.testing.assert_allclose(total, sum(xs.values()), atol=1e-5)
    assert abs(np.corrcoef(decode(masked["h0"]), xs["h0"])[0, 1]) < 0.2
    with pytest.raises(ThinGroupError):
        secure_sum({"a": np.ones(3)}, b"ctx", min_k=2)


def _key_round(ids, t):
    clients = {c: Client(c) for c in ids}
    for owner, c in clients.items():
        for holder, share in c.shares(ids, t).items():
            clients[holder].held[owner] = share
    return clients, {c: k.public_key for c, k in clients.items()}


@pytest.mark.parametrize("dropped", [["h3"], ["h1", "h4"]])
def test_secagg_recovers_exact_sum_after_dropouts(dropped):
    rng = np.random.default_rng(1)
    xs = {f"h{i}": rng.normal(0, 100, 500) for i in range(5)}  # t = 3 of 5
    total, masked = secure_sum(xs, b"ctx", min_k=3, return_masked=True, dropouts=dropped)
    np.testing.assert_allclose(total, sum(x for h, x in xs.items() if h not in dropped), atol=1e-5)
    assert sorted(masked) == sorted(set(xs) - set(dropped))


def test_secagg_refuses_when_fewer_than_threshold_survive():
    xs = {f"h{i}": np.ones(4) for i in range(5)}
    with pytest.raises(ThinGroupError):
        secure_sum(xs, b"ctx", min_k=3, dropouts=["h0", "h1", "h2"])
    with pytest.raises(ThinGroupError):  # t never falls below min_k: 3 survivors < min_k = 4
        secure_sum(xs, b"ctx", min_k=4, dropouts=["h0", "h1"])
    np.testing.assert_allclose(secure_sum(xs, b"ctx", min_k=4, dropouts=["h0"]), np.full(4, 4.0), atol=1e-6)
    clients, _ = _key_round(list(xs), t=3)
    with pytest.raises(ThinGroupError):  # a hospital won't help unmask a sum of two
        clients["h3"].reveal(["h3", "h4"], ["h0", "h1", "h2"])
    with pytest.raises(ThinGroupError):  # however the list is padded
        clients["h4"].reveal(["h3", "h4", "h4"], ["h0", "h1", "h2"])


def test_secagg_late_vector_of_dropped_hospital_stays_hidden():
    rng = np.random.default_rng(2)
    xs = {f"h{i}": rng.normal(0, 100, 500) for i in range(5)}
    clients, public = _key_round(list(xs), t=3)
    survivors = ["h0", "h1", "h2", "h3"]
    revealed = [clients[s].reveal(survivors, ["h4"]) for s in survivors]
    key = X25519PrivateKey.from_private_bytes(shamir_combine(dict(r["h4"] for r in revealed)))
    late = clients["h4"].double_masked_input(xs["h4"], public, b"ctx")  # h4's vector turns up after all
    stripped = late - pairwise_masks(key, "h4", {s: public[s] for s in survivors}, b"ctx", 500)
    assert abs(np.corrcoef(decode(stripped), xs["h4"])[0, 1]) < 0.2  # still hidden by h4's self-mask
    for s in survivors:  # and no survivor gives up a share of h4's seed now
        with pytest.raises(PermissionError):
            clients[s].reveal(survivors + ["h4"], [])
    # the self-mask is all that is left: with h4's seed the aggregator would have its input exactly
    np.testing.assert_allclose(decode(stripped - self_mask(clients["h4"]._seed, b"ctx", 500)), xs["h4"], atol=1e-6)


def test_sealed_shares_open_only_for_their_holder():
    a, b, c = Client("a"), Client("b"), Client("c")
    sealed = a.sealed_shares({x.id: x.enc_key for x in (a, b, c)}, 2, b"ctx")
    assert sorted(sealed) == ["b", "c"]  # a keeps its own share
    b.receive("a", a.enc_key, sealed["b"], b"ctx")
    pair = (a.held["a"], b.held["a"])  # 2 of 3 shares rebuild a's mask key and seed
    assert shamir_combine({x: k for x, k, _ in pair}) == a._sk.private_bytes_raw()
    assert shamir_combine({x: s for x, _, s in pair}) == a._seed
    for holder, context in ((c, b"ctx"), (b, b"other")):  # not c's share; not this context
        with pytest.raises(InvalidTag):
            holder.receive("a", a.enc_key, sealed["b"], context)


def _random_round(rng, n, min_length=1):
    """n hospitals with a random min_k, vector length, value range each, and dropouts (up to n - t)."""
    min_k = int(rng.integers(1, n + 1))
    t = max(n // 2 + 1, min_k)  # secure_sum's Shamir threshold
    length = int(rng.integers(min_length, 3001))
    xs = {f"h{i}": rng.uniform(-s, s, length) for i, s in enumerate(10.0 ** rng.uniform(-6, 9, n))}  # < MAX_ABS
    dropped = [str(h) for h in rng.choice(list(xs), int(rng.integers(0, n - t + 1)), replace=False)]
    return xs, min_k, dropped


def test_secagg_random_rounds_equal_the_plain_sum():
    rng = np.random.default_rng(3)
    for trial, n in enumerate(list(range(1, 25)) * 2):  # every group size from 1 to 24, twice
        xs, min_k, dropped = _random_round(rng, n)
        alive = [x for h, x in xs.items() if h not in dropped]
        case = f"trial {trial}: n={n}, min_k={min_k}, length={alive[0].size}, dropped={dropped}"
        got = secure_sum(xs, b"rand%d" % trial, min_k=min_k, dropouts=dropped)
        # the masks cancel exactly: bit for bit the survivors' unmasked fixed-point sum
        exact = decode(np.sum([encode(x) for x in alive], axis=0, dtype=np.uint64))
        np.testing.assert_array_equal(got, exact, err_msg=case)
        # which is the plain sum up to rounding: 2**-25 per value in fixed point, plus float64's own
        bound = len(alive) * (2.0 ** -25 + 2.0 ** -52 * np.sum(np.abs(alive), axis=0))
        assert np.all(np.abs(got - np.sum(alive, axis=0)) <= bound), case


def test_secagg_random_masked_vectors_hide_their_inputs():
    rng = np.random.default_rng(4)
    for trial, n in enumerate(range(1, 25)):
        xs, min_k, dropped = _random_round(rng, n, min_length=500)
        _, masked = secure_sum(xs, b"rand%d" % trial, min_k=min_k, dropouts=dropped, return_masked=True)
        for h, m in masked.items():
            case = f"trial {trial}: {h} of {n}"
            assert np.all(m != encode(xs[h])), case  # no coordinate is left unmasked
            r = np.corrcoef(decode(m), xs[h])[0, 1]
            # the masks come from `secrets`: an independent vector exceeds 6 / sqrt(length) about 2e-9 of the time
            assert abs(r) < 6 / np.sqrt(xs[h].size), f"{case}, r={r:.3f}"


def test_hierarchy_with_one_regional_round_equals_flat(nodes, network, frames):
    flat = fl.run(nodes, fl.FLConfig(mode="flat", rounds=3))
    nodes2 = [fl.Node(i, frames[i.hospital_id]) for i in network]
    hier = fl.run(nodes2, fl.FLConfig(mode="hier", rounds=3, min_k=1, secagg="regional"))
    np.testing.assert_allclose(flat.weights, hier.weights, atol=1e-5)


def test_dp_hits_target_epsilon(nodes):
    res = fl.run(nodes, fl.FLConfig(mode="hier", rounds=3, min_k=1, lr=0.5, dp=dpmod.DPConfig(epsilon=2.0)))
    eps = np.array(list(res.epsilons.values()))
    assert np.all(eps <= 2.0 + 1e-3) and np.all(eps > 1.9)


def test_torch_generator_gets_a_whole_state_from_the_os(monkeypatch):
    """DP-SGD on a node draws from all 624 words of torch's Mersenne Twister, taken from the operating system:
    torch keeps only 32 bits of a seed, and 2**32 seeds can all be tried."""
    torch.manual_seed(5)
    a = torch.rand(8)
    torch.manual_seed(5 + 2 ** 40)
    assert torch.equal(torch.rand(8), a)  # the bits above 32 made no difference
    words = np.random.default_rng(1).integers(0, 2 ** 32, 624, dtype=np.uint32)
    real = secrets.token_bytes
    monkeypatch.setattr(secrets, "token_bytes", lambda n: words.tobytes() if n == 4 * 624 else real(n))
    first = []
    for seed in (0, 1):  # whatever came before, including the normal sample torch caches after a randn
        torch.manual_seed(seed)
        torch.randn(1)
        dpmod.seed_torch_from_os()
        first.append(torch.randn(1))
    assert torch.equal(first[0], first[1])
    dpmod.seed_torch_from_os()
    mt = np.random.MT19937()  # numpy's Mersenne Twister with the same 624 words, mixed before its first output
    mt.state = {"bit_generator": "MT19937", "state": {"key": words, "pos": 624}}
    expected = ((mt.random_raw(5000) & 0xFFFFFF) * 2.0 ** -24).astype(np.float32)  # torch's float from 32 bits
    np.testing.assert_array_equal(torch.rand(5000).numpy(), expected)


def test_one_run_bound_and_no_noise_power(nodes):
    assert onerun.eps_lower_bound(50, 100) == 0.0
    assert onerun.eps_lower_bound(200, 200) == pytest.approx(4.19, abs=0.01)
    cfg = fl.FLConfig(mode="local", model="mlp", rounds=60, lr=1.0, select_best=False)
    loud = onerun.run(nodes, fl.FLConfig(**{**cfg.__dict__, "dp": dpmod.DPConfig(noise_multiplier=0.0)}))
    quiet = onerun.run(nodes, fl.FLConfig(**{**cfg.__dict__, "dp": dpmod.DPConfig(epsilon=1.0)}))
    assert loud["eps_lower_bound"] > quiet["eps_lower_bound"]
    assert not quiet["violation"]


def test_single_gradient_is_invertible_but_dp_gradient_is_not(nodes):
    cfg = fl.FLConfig(mode="flat", rounds=2)
    res = fl.run(nodes, cfg)
    out = inversion.probe(nodes, cfg, nodes[:2], res.weights)
    assert out["A_single_patient_gradient"] > 0.999
    assert out["D_single_patient_gradient_with_dp"] < 0.5


def test_ledger_chain_detects_tampering(tmp_path):
    led = Ledger(tmp_path / "l.jsonl")
    led.append("dp_count", node="h001", epsilon=0.1, query="q")
    led.append("model_release", artifact_id="m", epsilon_max=3.0, delta=1e-5, unit_of_privacy="patient",
               accountant="RDP", sigma_min=1.0, sigma_max=2.0, max_grad_norm=1.0, steps_max=10)
    assert led.verify() and "(3.00, 1e-05)-DP" in led.privacy_statement()
    lines = led.path.read_text().splitlines()
    led.path.write_text(lines[0].replace('"epsilon": 0.1', '"epsilon": 0.01') + "\n" + lines[1] + "\n")
    assert not led.verify()


def test_federated_recalibration_matches_pooled_fit_and_folds_into_model(nodes):
    from sklearn.linear_model import LogisticRegression
    res = fl.run(nodes, fl.FLConfig(mode="hier", rounds=3, min_k=1, secagg="regional", lr=1.0))
    a, c = fl.federated_recalibrate(nodes, res, slope=True)
    z = np.concatenate([fl._logits("logreg", res.weights, n.X["val"]) for n in nodes])
    y = np.concatenate([n.y["val"] for n in nodes])
    ref = LogisticRegression(C=1e9, tol=1e-10, max_iter=1000).fit(z.reshape(-1, 1), y)
    assert a == pytest.approx(ref.coef_[0, 0], rel=1e-3) and c == pytest.approx(ref.intercept_[0], abs=1e-3)
    folded = fl.fold_recalibration("logreg", res.weights, a, c)
    np.testing.assert_allclose(fl._logits("logreg", folded, nodes[0].X["val"]),
                               a * fl._logits("logreg", res.weights, nodes[0].X["val"]) + c, rtol=1e-4, atol=1e-4)


def test_intercept_only_recalibration_matches_observed_rate(nodes):
    res = fl.run(nodes, fl.FLConfig(mode="hier", rounds=3, min_k=1, secagg="regional", lr=1.0))
    a, c = fl.federated_recalibrate(nodes, res)
    assert a == 1.0
    w = fl.fold_recalibration("logreg", res.weights, a, c)
    p = np.concatenate([fl.predict("logreg", w, n.X["val"]) for n in nodes])
    y = np.concatenate([n.y["val"] for n in nodes])
    assert p.mean() == pytest.approx(y.mean(), abs=1e-4)  # calibration-in-the-large on validation


def test_intercept_recalibration_survives_newton_overshoot():
    """Every predicted risk is under 5% but 10% died. Plain Newton steps overshoot to risks near 1, then
    near 0, where the Hessian is almost 0 and the intercept runs off to -7e7 (E12 at eps=1 got -2e8)."""
    from types import SimpleNamespace

    import torch
    from scipy.optimize import brentq
    node = SimpleNamespace(id="h001", X={"val": torch.linspace(-9, -3, 100).reshape(-1, 1)},
                           y={"val": (np.arange(100) >= 90).astype(np.float32)})
    res = fl.RunResult(fl.FLConfig(mode="central"), np.array([1.0, 0.0]), 0)  # logit = the feature
    z, y = fl._logits("logreg", res.weights, node.X["val"]), node.y["val"]
    plain = 0.0
    with np.errstate(over="ignore"):
        for _ in range(15):  # the unguarded update
            p = 1 / (1 + np.exp(-(z + plain)))
            plain -= (p - y).sum() / ((p * (1 - p)).sum() + 1e-6)
    assert abs(plain) > 1e6
    a, c = fl.federated_recalibrate([node], res)
    exact = brentq(lambda t: (1 / (1 + np.exp(-(z + t)))).sum() - y.sum(), -50, 50)
    assert a == 1.0 and c == pytest.approx(exact, abs=1e-8)


def test_site_intercepts_shrink_each_hospitals_calibration_gap(nodes):
    res = fl.run(nodes, fl.FLConfig(mode="hier", rounds=3, min_k=1, secagg="regional", lr=0.3))
    personal = fl.local_intercepts(nodes, res)
    for n in nodes:
        y = n.y["val"]
        gap_global = abs(fl.predict("logreg", res.weights, n.X["val"]).mean() - y.mean())
        gap_site = abs(fl.predict("logreg", personal[n.id], n.X["val"]).mean() - y.mean())
        assert gap_site <= gap_global + 1e-9
        assert np.allclose(personal[n.id][:-1], res.weights[:-1])  # only the intercept moves


def test_dp_arms_tune_on_proxy_and_train_once(network, frames):
    from harmonifl import experiments as ex
    cfg = fl.FLConfig(mode="hier", rounds=2, min_k=1, secagg="regional", dp=dpmod.DPConfig(epsilon=3.0))
    proxy = (network, frames)  # stands in for the public synthetic proxy network
    res, nodes, private_runs, tuned_on = ex._tuned(network, frames, cfg, 0, True, proxy=proxy)
    assert private_runs == 1 and "proxy" in tuned_on and res.cfg.lr in ex.DP_LR_GRID
    res2, _, k2, where = ex._tuned(network, frames, fl.FLConfig(mode="hier", rounds=2, min_k=1), 0, True, proxy=proxy)
    assert k2 == len(ex.LR_GRID) and where == "validation data"


def test_calibration_in_the_large():
    import numpy as np
    from harmonifl.metrics import calibration_in_the_large
    y = np.array([1] * 20 + [0] * 80)
    p = np.full(100, 0.1)
    expected = np.log(0.2 / 0.8) - np.log(0.1 / 0.9)
    assert abs(calibration_in_the_large(y, p) - expected) < 1e-6
    assert abs(calibration_in_the_large(y, np.full(100, 0.2))) < 1e-6


def test_reliability_bins_match_ece_and_show_miscalibration():
    from harmonifl.metrics import ece, reliability_bins
    rng = np.random.default_rng(0)
    p = rng.uniform(0.02, 0.6, 20000)
    y = (rng.random(20000) < p).astype(float)
    bins = reliability_bins(y, p)
    assert len(bins) == 10 and sum(n for _, _, n in bins) == len(y)
    assert [q for q, _, _ in bins] == sorted(q for q, _, _ in bins)  # lowest risk first
    assert sum(abs(o - q) * n for q, o, n in bins) / len(y) == pytest.approx(ece(y, p))  # the same bins as ECE
    assert all(abs(o - q) < 0.04 for q, o, _ in bins)  # a calibrated model sits on the diagonal
    over = 1 / (1 + np.exp(-2 * np.log(p / (1 - p))))  # overconfident: same ranking, risks pushed to the extremes
    low, *_, high = reliability_bins(y, over)
    assert low[1] > low[0] + 0.03 and high[1] < high[0] - 0.03


def test_reliability_is_pooled_and_not_in_hospital_summaries(nodes):
    """Per-bin counts stay in the simulator's pooled evaluation; the per-hospital summary, which a node
    also returns over HTTP, carries none."""
    res = fl.run(nodes, fl.FLConfig(mode="flat", rounds=2, min_k=1))
    ev = fl.evaluate(nodes, res)
    assert sum(n for _, _, n in ev["reliability"]) == sum(node.n("test") for node in nodes)
    assert all("reliability" not in m for m in ev["per_node"].values())
