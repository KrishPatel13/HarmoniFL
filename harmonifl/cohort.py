"""One cohort definition, executed identically at every node against its OMOP database.

Cohort: adults (>= 18), ICU stay >= 24 h, known discharge disposition, and (by default) only
the patient's FIRST ICU stay. One example per patient means per-example DP-SGD is
patient-level DP by construction. `first_stay_only=False` gives the record-level variant (E6).
Features: mean/min/max of 18 standard measurements in the first 24 h, plus age and sex.
Label: death during the hospital visit that contains the ICU stay.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import duckdb
import numpy as np
import pandas as pd

from .vocab import MEASURES, STANDARD, Vocabulary


@dataclass(frozen=True)
class CohortSpec:
    min_age: int = 18
    min_icu_hours: int = 24
    window_hours: int = 24
    first_stay_only: bool = True
    drop_implausible: bool = True  # standard outlier removal; values stay in OMOP and in the DQ checks

    def to_dict(self) -> dict:
        return asdict(self)


AGGS = ("mean", "min", "max")
FEATURES = ["age", "male"] + [f"{m.key}_{a}" for m in MEASURES for a in AGGS] + [f"{m.key}_missing" for m in MEASURES]


def cohort_sql(spec: CohortSpec) -> str:
    first = "AND stay_rank = 1" if spec.first_stay_only else ""
    return f"""
    WITH stays AS (
      SELECT vd.visit_detail_id, vd.person_id, vd.visit_detail_start_datetime AS t0,
             vd.visit_detail_end_datetime AS t1, vo.visit_start_datetime AS vs, vo.visit_end_datetime AS ve,
             vo.discharged_to_source_value AS disch, p.gender_concept_id,
             year(vd.visit_detail_start_datetime) - p.year_of_birth AS age,
             row_number() OVER (PARTITION BY vd.person_id
                                ORDER BY vd.visit_detail_start_datetime, vd.visit_detail_id) AS stay_rank
      FROM visit_detail vd
      JOIN visit_occurrence vo ON vo.visit_occurrence_id = vd.visit_occurrence_id
      JOIN person p ON p.person_id = vd.person_id)
    SELECT s.visit_detail_id, s.person_id, s.t0, s.age, s.gender_concept_id,
           coalesce(d.death_datetime BETWEEN s.vs AND s.ve + INTERVAL 1 DAY, false) AS died,
           d.death_datetime
    FROM stays s LEFT JOIN death d ON d.person_id = s.person_id
    WHERE s.age >= {spec.min_age} AND s.t1 - s.t0 >= INTERVAL {spec.min_icu_hours} HOUR
      AND s.disch IS NOT NULL {first}
    """


def build(con: duckdb.DuckDBPyConnection, vocab: Vocabulary, spec: CohortSpec = CohortSpec()) -> pd.DataFrame:
    """Return one row per cohort stay: identifiers, FEATURES (NaN = not observed) and `label`."""
    cohort = con.execute(cohort_sql(spec) + " ORDER BY s.visit_detail_id").df()  # SQL row order is not stable
    con.register("_cohort", cohort)
    bounds = ", ".join(f"({vocab.measure_id(m.key)}, {m.plausible[0]}, {m.plausible[1]})" for m in MEASURES)
    plausible = "AND m.value_as_number BETWEEN b.lo AND b.hi" if spec.drop_implausible else ""
    agg = con.execute(f"""
        WITH b(cid, lo, hi) AS (VALUES {bounds})
        SELECT c.visit_detail_id, m.measurement_concept_id AS cid,
               avg(m.value_as_number) AS mean, min(m.value_as_number) AS min, max(m.value_as_number) AS max
        FROM _cohort c JOIN measurement m ON m.visit_detail_id = c.visit_detail_id
        JOIN b ON b.cid = m.measurement_concept_id
        WHERE m.measurement_datetime >= c.t0
          AND m.measurement_datetime < c.t0 + INTERVAL {spec.window_hours} HOUR
          AND m.unit_concept_id <> 0 {plausible}
        GROUP BY 1, 2""").df()
    con.unregister("_cohort")
    key_of = {vocab.measure_id(m.key): m.key for m in MEASURES}
    agg["key"] = agg.cid.map(key_of)
    wide = agg.dropna(subset=["key"]).pivot(index="visit_detail_id", columns="key", values=list(AGGS))
    wide.columns = [f"{key}_{a}" for a, key in wide.columns]
    out = cohort.set_index("visit_detail_id").join(wide, how="left")
    out["male"] = (out.gender_concept_id == STANDARD["gender_male"][0]).astype(float)
    for m in MEASURES:
        for a in AGGS:
            if f"{m.key}_{a}" not in out:
                out[f"{m.key}_{a}"] = np.nan
        out[f"{m.key}_missing"] = out[f"{m.key}_mean"].isna().astype(float)
    out["label"] = out.died.astype(int)
    return out.reset_index()[["visit_detail_id", "person_id", "t0", "death_datetime"] + FEATURES + ["label"]]

