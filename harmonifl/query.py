"""Federated stratified counts answered within each hospital's policy (query layer, v0).

A researcher asks for a count of the cohort broken down by some attributes (age band, sex,
outcome, one diagnosis). Each hospital answers on its own data at the most detailed level *its* policy allows:
the age-band width is the wider of the requested width and the hospital's `min_age_band_years`.
Every cell gets discrete Laplace noise (each patient is in exactly one cell, so the whole table costs
`epsilon` by parallel composition) and cells below the hospital's `min_cell` are suppressed.
The answer states which level was used and why, and every answer is charged to the hospital's
count budget and written to the ledger.

This is deliberately the simple, data-independent version. Choosing the *least detailed*
answer that still answers the researcher's question (Topic 1) and consent-aware, formally
verified generalisation (Topic 2) are meant to build on this interface.
"""
from __future__ import annotations

import math
import secrets
from dataclasses import asdict, dataclass, field
from itertools import product
from random import Random

import duckdb

from .analytics import discrete_laplace
from .cohort import CohortSpec, cohort_sql
from .diagnoses import DIAGNOSES
from .ledger import Ledger
from .policy import CountBudget, Policy, PolicyRefusal
from .vocab import STANDARD

GROUPABLE = ("age_band", "sex", "died", "diagnosis")
ANY = "any"  # any diagnosis at all, which shows how many patients a hospital records none for
OLDEST_BAND = 90  # eICU records every age over 89 as 90, so bands beyond 90 could only show noise
# A hospital sees only its own patients, so no answer can say who was also counted elsewhere.
OVERLAP_WARNING = ("Combined counts are not distinct patients: someone treated at several hospitals "
                   "is counted at each of them.")
DETAIL_WARNING = ("This table is too detailed to add up: small groups are hidden and empty ones can show noise, "
                  "so totals read from it can be far too high or too low. Use fewer groups or wider age bands.")
DIAGNOSIS_WARNING = ("A diagnosis counts if it was recorded during the first ICU stay. Hospitals differ in how much "
                     "they record, so a patient without a recorded diagnosis may still have had it.")


@dataclass
class CountQuery:
    group_by: tuple[str, ...] = ("age_band", "sex")
    age_band_years: int = 10
    epsilon: float = 0.1
    cohort: CohortSpec = field(default_factory=CohortSpec)
    measure: str = "patient_count"
    # Counts only patients with it, or compares them with everyone else if group_by has "diagnosis".
    diagnosis: str | None = None

    @classmethod
    def from_dict(cls, spec: dict) -> "CountQuery":
        """Decode the same wire format emitted by to_dict, without dropping filters."""
        if not isinstance(spec, dict):
            raise ValueError("Expected a count query object")
        args = dict(spec)
        cohort = args.pop("cohort", {})
        if not isinstance(cohort, dict):
            raise ValueError("Expected cohort filters")
        args.setdefault("group_by", ())
        try:
            return cls(cohort=CohortSpec(**cohort), **args)
        except TypeError as exc:
            raise ValueError("Invalid query or cohort fields") from exc

    def __post_init__(self):
        if self.measure != "patient_count":
            raise ValueError("Only patient_count is supported")
        if not isinstance(self.cohort, CohortSpec):
            raise ValueError("Require a cohort definition")
        for v in (self.cohort.min_age, self.cohort.min_icu_hours):
            if type(v) is not int or not 0 <= v <= 1_000_000:
                raise ValueError("Cohort thresholds must be nonnegative integers up to 1000000")
        if (type(self.cohort.window_hours) is not int or self.cohort.window_hours != 24
                or self.cohort.drop_implausible is not True):
            raise ValueError("Only min_age and min_icu_hours are configurable count filters")
        if not isinstance(self.group_by, (list, tuple)) or not all(isinstance(v, str) for v in self.group_by):
            raise ValueError("Expected a list of group-by dimensions")
        self.group_by = tuple(self.group_by)
        bad = set(self.group_by) - set(GROUPABLE)
        if bad:
            raise ValueError(f"cannot group by {sorted(bad)}; choose from {list(GROUPABLE)}")
        if len(set(self.group_by)) != len(self.group_by):
            raise ValueError("Duplicate group-by dimension")
        if self.diagnosis is not None and self.diagnosis not in (*DIAGNOSES, ANY):
            raise ValueError(f"Unknown diagnosis; choose from {[*DIAGNOSES, ANY]}")
        if "diagnosis" in self.group_by and self.diagnosis is None:
            raise ValueError("Say which diagnosis to group by")
        if (type(self.age_band_years) is not int or type(self.epsilon) not in (int, float)
                or not math.isfinite(self.epsilon)):
            raise ValueError("Use a finite budget and integer age width")
        if self.cohort.first_stay_only is not True:
            raise ValueError("Patient counts require the first stay per person")
        if self.epsilon <= 0 or not 1 <= self.age_band_years <= 120:
            raise ValueError("epsilon must be > 0 and 1 <= age_band_years <= 120")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["group_by"] = list(self.group_by)
        if self.diagnosis is None:
            del d["diagnosis"]  # a node from before diagnoses can still read the query
        return d


def _last_band(width: int) -> int:
    """Where the last age band starts. It is open-ended."""
    return OLDEST_BAND // width * width


def too_detailed(answers) -> bool:
    """Do the cells hold too few patients to be added up? Uses only what the hospitals released.

    Counts below min_cell are hidden, and noise of about 1/epsilon can lift an empty cell above it. Both
    matter less the more patients a cell holds. docs/results/count-detail.md shows why the limit is 3 times.
    """
    shown = needed = 0
    for a in answers:
        cells = len(a["cells"]) + a["suppressed_cells"]
        if cells > 1:  # a single total cannot be less detailed
            shown += sum(c["count"] for c in a["cells"])
            needed += 3 * max(a["min_cell"], 1 / a["epsilon"]) * cells
    return shown < needed


def _recorded(diagnosis: str) -> str:
    """SQL for whether a diagnosis was recorded during the ICU stay of cohort row c."""
    stays = "SELECT visit_detail_id FROM condition_occurrence WHERE visit_detail_id IS NOT NULL"
    if diagnosis != ANY:
        stays += (" AND condition_concept_id IN (SELECT concept_id FROM concept WHERE vocabulary_id = 'SNOMED' "
                  f"AND concept_code = '{DIAGNOSES[diagnosis].snomed}')")
    return f"c.visit_detail_id IN ({stays})"


def _cells(con: duckdb.DuckDBPyConnection, q: CountQuery, width: int) -> dict[tuple, int]:
    # The output domain must be public. Noising only observed cells discloses
    # which categories are present, including through the suppressed-cell count.
    top = _last_band(width)
    cols = {"age_band": f"least(floor(c.age / {width}) * {width}, {top})",
            "sex": f"CASE WHEN c.gender_concept_id = {STANDARD['gender_male'][0]} THEN 'male' "
                   "ELSE 'female_or_unknown' END",
            "died": "c.died::INT"}
    only = ""
    if "diagnosis" in q.group_by:
        cols["diagnosis"] = f"({_recorded(q.diagnosis)})::INT"
    elif q.diagnosis:
        only = f" WHERE {_recorded(q.diagnosis)}"
    sel = [f"{cols[g]} AS {g}" for g in q.group_by]
    by = ", ".join(str(i+1) for i in range(len(sel)))
    sql = (f"SELECT {', '.join(sel + ['count(DISTINCT c.person_id) AS n'])} "
           f"FROM ({cohort_sql(q.cohort)}) c{only}")
    if by:
        sql += f" GROUP BY {by} ORDER BY {by}"
    rows = con.execute(sql).fetchall()
    observed = {tuple(r[:-1]): int(r[-1]) for r in rows}
    start = min(top, q.cohort.min_age // width * width)
    domains = {"age_band": range(start, top + 1, width),
               "sex": ("male", "female_or_unknown"), "died": (0, 1), "diagnosis": (1, 0)}
    return {key: observed.get(key, 0) for key in product(*(domains[g] for g in q.group_by))}


def answer(con: duckdb.DuckDBPyConnection, q: CountQuery, policy: Policy, budget: CountBudget,
           rng: Random) -> dict:
    """One hospital's answer. Raises PolicyRefusal if the policy forbids it or the budget is spent."""
    if budget.policy != policy:
        raise ValueError("Budget does not match hospital policy")
    q = CountQuery.from_dict(q.to_dict())  # validate even if the caller modified a query
    if q.diagnosis:
        policy.check_output("diagnosis_counts")
        tables = {name for name, in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        if "condition_occurrence" not in tables:
            raise PolicyRefusal(policy.hospital_id, "no_diagnoses", "the hospital's database holds no diagnoses")
    budget.spend(q.epsilon)  # checks participation, 'counts' output and the remaining budget
    width = max(q.age_band_years, policy.min_age_band_years) if "age_band" in q.group_by else None
    reason = None
    if width is not None:
        reason = ("as requested" if width == q.age_band_years
                  else f"widened from {q.age_band_years} to the hospital's minimum of {width} years")
    cells = []
    suppressed = 0
    recorded = f"{DIAGNOSES[q.diagnosis].label if q.diagnosis in DIAGNOSES else 'diagnosis'} recorded"
    for key, n in _cells(con, q, width or 1).items():
        noisy = n + discrete_laplace(q.epsilon, rng)
        label = dict(zip(q.group_by, key))
        if "age_band" in label:
            lo = int(label["age_band"])
            label["age_band"] = (f"{lo}+" if lo == _last_band(width) else str(lo) if width == 1
                                 else f"{lo}-{lo + width - 1}")
        if "diagnosis" in label:
            label["diagnosis"] = recorded if label["diagnosis"] else f"no {recorded}"
        if noisy < policy.min_cell:
            suppressed += 1
            continue
        cells.append({**label, "count": noisy})
    dimensions = {}
    for key in q.group_by:
        detail, why = "category", "requested category"
        if key == "age_band":
            detail, why = ("exact_year" if width == 1 else "band"), reason
        elif key == "sex":
            why = "male versus female or unknown"
        elif key == "diagnosis":
            why = "recorded in the first ICU stay or not"
        dimensions[key] = {"level": detail if cells else "suppressed", "reason": why}
    if not cells:
        reason = "no noisy cell reached the hospital minimum"
    elif not q.group_by:
        reason = "a total answers the request"
    level = "suppressed" if not cells else ("total" if not q.group_by else "stratified")
    out = {"hospital": policy.hospital_id, "age_band_years": width, "level_reason": reason or "as requested",
           "output_level": level, "dimensions": dimensions, "measure": q.measure,
           "suppression_rule": "withhold each noisy count below min_cell",
           "cells": cells, "suppressed_cells": suppressed, "epsilon": q.epsilon, "min_cell": policy.min_cell}
    return {**out, "too_detailed": too_detailed([out])}


def federated_counts(dbs: dict[str, str], q: CountQuery, policies: dict[str, Policy],
                     budgets: dict[str, CountBudget], ledger: Ledger) -> dict:
    """Ask every hospital; sum the released cells. Refusals and suppressions are reported, not hidden.

    Each hospital draws its noise from fresh operating-system randomness: with a seed anyone could
    know, the noise could be subtracted.

    Cells are added only where hospitals used the same age-band width; hospitals that had to
    answer more coarsely are reported separately rather than forced onto a finer grid.

    A patient treated at several hospitals is counted at each of them. When more than one hospital
    answers, `overlap_warning` says that the combined cells are not distinct patients.
    """
    answers, refusals = {}, []
    for hid, db in sorted(dbs.items()):
        con = duckdb.connect(db, read_only=True)
        try:
            answers[hid] = answer(con, q, policies[hid], budgets[hid], secrets.SystemRandom())
            ledger.append("dp_count", node=hid, query="stratified_count", spec=q.to_dict(), epsilon=q.epsilon,
                          mechanism="discrete Laplace", sensitivity=1, policy_hash=policies[hid].digest,
                          age_band_years=answers[hid]["age_band_years"],
                          suppressed=answers[hid]["suppressed_cells"])
        except PolicyRefusal as r:
            refusals.append(r.to_dict())
            ledger.append("refusal", **r.to_dict(), request="stratified_count", policy_hash=policies[hid].digest)
        finally:
            con.close()
    by_width: dict = {}
    for a in answers.values():
        table = by_width.setdefault(a["age_band_years"], {})
        for cell in a["cells"]:
            key = tuple((k, v) for k, v in cell.items() if k != "count")
            table[key] = table.get(key, 0) + cell["count"]
    combined = {(f"{w}y" if w else "no_age_band"): [{**dict(k), "count": v}
                                                     for k, v in sorted(t.items(), key=lambda kv: str(kv[0]))]
                for w, t in by_width.items()}
    return {"query": q.to_dict(), "per_hospital": answers, "combined_by_age_band_width": combined,
            "overlap_warning": OVERLAP_WARNING if len(answers) > 1 else None,
            "detail_warning": DETAIL_WARNING if too_detailed(answers.values()) else None,
            "diagnosis_warning": DIAGNOSIS_WARNING if q.diagnosis else None, "refusals": refusals}
