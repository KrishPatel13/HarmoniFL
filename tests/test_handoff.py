"""A synthetic handoff requires two linked input files and no access to upstream sites."""
import hashlib
import json

import numpy as np
import pytest

from harmonifl import handoff as h
from harmonifl.ledger import Ledger


def _read(path):
    return json.loads(path.read_bytes())


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def chain(tmp_path_factory):
    home = tmp_path_factory.mktemp("handoff")
    first, second = home / "a" / "first.json", home / "b" / "second.json"
    a = h.run("start", first.parent)
    assert a["sha256"] == _digest(first)
    args = dict(first=first, first_sha=a["sha256"])
    b = h.run("continue", second.parent, **args)
    assert b["sha256"] == _digest(second)
    assert a["run"] == b["run"] and a["fits"] == 6 and b["fits"] == 3
    return dict(**args, second=second, second_sha=b["sha256"])


def test_online_steps_match_file_handoff_and_target_never_fits(chain, tmp_path, monkeypatch):
    a, b = _read(chain["first"]), _read(chain["second"])
    assert b["parent"] == chain["first_sha"]
    assert a["weights"] != a["longer"] and b["weights"] != a["weights"]
    assert set(b) == {"weights", "run", "device", "features", "stage", "protocol", "parent"}
    # Replay the second site's updates independently starting at the short checkpoint.
    site = h._site("continue", tmp_path / "replay", "cpu")
    site.node.set_normalization(np.array(a["mean"]), np.array(a["std"]))
    cfg = h.fl.FLConfig(mode="sequential", rounds=1, lr=.05)
    w = np.asarray(a["weights"])
    for i in range(3, 6):
        w = h.fl.local_train(site.node, w, cfg, h.fl._seed(i, site.node.id))
    np.testing.assert_allclose(b["weights"], w, rtol=1e-6, atol=1e-7)

    def forbidden(*args, **kwargs):
        pytest.fail("the held-out site attempted to train or fit a scaler")

    monkeypatch.setattr(h.fl, "local_train", forbidden)
    monkeypatch.setattr(h.fl, "federated_normalization", forbidden)
    out = tmp_path / "c"
    result = h.run("evaluate", out, **chain)
    scores = _read(out / "scores.json")
    assert result["fits"] == scores["training_updates"] == 0
    assert result["run"] == a["run"] == scores["run"]
    assert scores["first_sha"] == _digest(chain["first"])
    assert scores["second_sha"] == _digest(chain["second"])
    assert set(scores["scores"]) == {"first", "first_longer", "continued"}
    for values in scores["scores"].values():
        assert set(values) == {"auroc", "brier"}
        assert all(0 <= x <= 1 for x in values.values())
    for directory in (chain["first"].parent, chain["second"].parent, out):
        log = Ledger(directory / "local.jsonl", read_only=True)
        assert log.verify()
        receipt = log.entries()[-1]
        assert receipt["output_sha"] == _digest(directory / receipt["output"])
    assert sorted(p.name for p in out.iterdir()) == ["local.jsonl", "scores.json"]


@pytest.mark.parametrize("case", ["corrupt", "wrong_parent", "wrong_run", "features", "scale",
                                  "extra", "nonfinite", "dimension", "wrong_stage", "no_update"])
def test_mismatches_rejected_before_building_target(chain, tmp_path, case):
    args = dict(chain)
    first = _read(args["first"])
    second = _read(args["second"])
    if case == "corrupt":
        args["first_sha"] = "0" * 64
    else:
        if case == "wrong_parent":
            second["parent"] = "0" * 64
        elif case == "wrong_run":
            second["run"] = "0" * 32
        elif case == "features":
            second["features"].reverse()
        elif case == "scale":
            first["std"][0] = 0
            path = tmp_path / "first.json"
            path.write_text(json.dumps(first))
            args.update(first=path, first_sha=_digest(path))
            second["parent"] = args["first_sha"]
        elif case == "extra":
            second["rows"] = []
        elif case == "nonfinite":
            second["weights"][0] = float("inf")
        elif case == "dimension":
            second["weights"].pop()
        elif case == "wrong_stage":
            second["stage"] = "start"
        elif case == "no_update":
            second["weights"] = first["weights"]
        path = tmp_path / "second.json"
        path.write_text(json.dumps(second))
        args.update(second=path, second_sha=_digest(path))
    with pytest.raises(ValueError):
        h.run("evaluate", tmp_path / "out", **args)
    assert not (tmp_path / "out").exists()


def test_missing_input_and_overwrite_refused(tmp_path):
    with pytest.raises(ValueError):
        h.run("continue", tmp_path / "unused")
    with pytest.raises(FileExistsError):
        h.run("start", tmp_path)
