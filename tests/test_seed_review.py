import pytest
from scripts.seed_review import compare, summarize


def test_balanced_runs():
    rows = [dict(experiment="A", seed=i, auroc=i / 5) for i in range(5)]
    s = summarize(rows)
    assert s["A"]["mean"] == pytest.approx(.4)
    assert compare([s, s])["A"]["mean_range"] == 0
    for bad in (rows[:-1], rows + rows, rows + [dict(experiment="B", seed=1, auroc=None)]):
        with pytest.raises(ValueError):
            summarize(bad)
    with pytest.raises(ValueError):
        compare([s, {}])
