"""docs/results/count-detail.md rests on these averages, so they must match what the query really does."""
import pathlib
from random import Random
from runpy import run_path

import duckdb
import numpy as np
import pytest

from harmonifl.analytics import dp_count
from harmonifl.cohort import CohortSpec, cohort_sql

ROOT = pathlib.Path(__file__).resolve().parents[1]
_script = run_path(str(ROOT / "scripts/count_detail.py"))
measure, shown = _script["measure"], _script["shown"]


@pytest.mark.parametrize("patients,epsilon", [(0, 0.1), (5, 0.3), (10, 1.0), (30, 0.1)])
def test_averages_match_the_real_noise(patients, epsilon):
    rng = Random(1)
    draws = np.array([dp_count(patients, epsilon, rng, suppress_below=11) or 0 for _ in range(20_000)])
    average, variance = shown([patients], epsilon, 11)
    assert abs(draws.mean() - average[0]) < 4 * (variance[0] / len(draws)) ** 0.5
    assert draws.var() == pytest.approx(variance[0], rel=0.1)


def test_more_detail_gives_a_worse_answer_to_the_same_question(network, tmp_path):
    rows = measure(pathlib.Path(network[0].db_path).parents[1])
    least, most = rows[0], rows[-1]
    assert least["cells"] == 2 and most["cells"] == 64
    deaths = 0
    for site in network:
        with duckdb.connect(site.db_path, read_only=True) as con:
            deaths += con.execute(f"SELECT count(DISTINCT person_id) FROM ({cohort_sql(CohortSpec())}) "
                                  "WHERE died").fetchone()[0]
    assert {row["exact"] for row in rows} == {deaths}  # every table holds the answer
    for (few, _), (many, _) in zip(least["deaths"], most["deaths"]):
        assert abs(few - least["exact"]) < abs(many - least["exact"])
    assert not any(least["warned"]) and all(most["warned"])
    (tmp_path / "SOURCE").write_text("eicu")
    with pytest.raises(ValueError, match="Synthetic networks only"):
        measure(tmp_path)
