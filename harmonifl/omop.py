"""OMOP CDM v5.4 subset in DuckDB: one database file per hospital node.

Only the tables and columns HarmoniFL needs are created; names and required fields follow
CDM v5.4 so standard OHDSI tooling (DataQualityDashboard, Achilles) can be pointed at a full
CDM later. Unmapped source codes are kept with concept_id 0, per OMOP convention.
"""
from __future__ import annotations

import hashlib
import importlib.resources
import pathlib

import duckdb
import pandas as pd

from .vocab import BY_LOINC, Vocabulary

DDL = """
CREATE TABLE IF NOT EXISTS concept (concept_id INTEGER PRIMARY KEY, concept_name VARCHAR,
  domain_id VARCHAR, vocabulary_id VARCHAR, concept_code VARCHAR, standard_concept VARCHAR);
CREATE TABLE IF NOT EXISTS source_to_concept_map (source_code VARCHAR, source_vocabulary_id VARCHAR,
  source_code_description VARCHAR, target_concept_id INTEGER, target_vocabulary_id VARCHAR);
CREATE TABLE IF NOT EXISTS care_site (care_site_id BIGINT PRIMARY KEY, care_site_name VARCHAR,
  care_site_source_value VARCHAR);
CREATE TABLE IF NOT EXISTS person (person_id BIGINT PRIMARY KEY, gender_concept_id INTEGER NOT NULL,
  year_of_birth INTEGER NOT NULL, race_concept_id INTEGER NOT NULL, ethnicity_concept_id INTEGER NOT NULL,
  care_site_id BIGINT, person_source_value VARCHAR, gender_source_value VARCHAR, race_source_value VARCHAR);
CREATE TABLE IF NOT EXISTS visit_occurrence (visit_occurrence_id BIGINT PRIMARY KEY, person_id BIGINT NOT NULL,
  visit_concept_id INTEGER NOT NULL, visit_start_date DATE NOT NULL, visit_start_datetime TIMESTAMP,
  visit_end_date DATE NOT NULL, visit_end_datetime TIMESTAMP, visit_type_concept_id INTEGER NOT NULL,
  care_site_id BIGINT, visit_source_value VARCHAR, discharged_to_source_value VARCHAR);
CREATE TABLE IF NOT EXISTS visit_detail (visit_detail_id BIGINT PRIMARY KEY, person_id BIGINT NOT NULL,
  visit_detail_concept_id INTEGER NOT NULL, visit_detail_start_date DATE NOT NULL,
  visit_detail_start_datetime TIMESTAMP, visit_detail_end_date DATE NOT NULL,
  visit_detail_end_datetime TIMESTAMP, visit_detail_type_concept_id INTEGER NOT NULL, care_site_id BIGINT,
  visit_detail_source_value VARCHAR, visit_occurrence_id BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS measurement (measurement_id BIGINT PRIMARY KEY, person_id BIGINT NOT NULL,
  measurement_concept_id INTEGER NOT NULL, measurement_date DATE NOT NULL, measurement_datetime TIMESTAMP,
  measurement_type_concept_id INTEGER NOT NULL, value_as_number DOUBLE, unit_concept_id INTEGER,
  visit_occurrence_id BIGINT, visit_detail_id BIGINT, measurement_source_value VARCHAR,
  unit_source_value VARCHAR, value_source_value VARCHAR);
CREATE TABLE IF NOT EXISTS condition_occurrence (condition_occurrence_id BIGINT PRIMARY KEY, person_id BIGINT NOT NULL,
  condition_concept_id INTEGER NOT NULL, condition_start_date DATE NOT NULL, condition_start_datetime TIMESTAMP,
  condition_type_concept_id INTEGER NOT NULL, visit_occurrence_id BIGINT, visit_detail_id BIGINT,
  condition_source_value VARCHAR);
CREATE TABLE IF NOT EXISTS death (person_id BIGINT PRIMARY KEY, death_date DATE NOT NULL,
  death_datetime TIMESTAMP, death_type_concept_id INTEGER);
"""
TABLE_ORDER = ["care_site", "person", "visit_occurrence", "visit_detail", "measurement", "condition_occurrence", "death"]


def person_id(source: str) -> int:
    """Stable 63-bit id from a source patient identifier."""
    return int.from_bytes(hashlib.sha256(source.encode()).digest()[:8], "big") >> 1


def load_source_to_concept_map(vocab: Vocabulary) -> pd.DataFrame:
    path = importlib.resources.files("harmonifl") / "mappings" / "source_to_concept_map.csv"
    stcm = pd.read_csv(path, dtype=str)
    stcm["target_concept_id"] = [vocab.ids[("LOINC", c)] for c in stcm.target_loinc]
    stcm["key"] = [BY_LOINC[c].key for c in stcm.target_loinc]
    stcm["target_vocabulary_id"] = "LOINC"
    return stcm


def create_node_db(path: str | pathlib.Path, vocab: Vocabulary,
                   stcm: pd.DataFrame | None = None) -> duckdb.DuckDBPyConnection:
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    con.execute(DDL)
    concepts = vocab.concept_table()
    con.execute("INSERT INTO concept SELECT * FROM concepts")
    if stcm is not None:
        cols = stcm[["source_code", "source_vocabulary_id", "source_code_description", "target_concept_id",
                     "target_vocabulary_id"]]
        con.execute("INSERT INTO source_to_concept_map SELECT * FROM cols")
    return con


def insert(con: duckdb.DuckDBPyConnection, frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    if "condition_occurrence" not in frames:  # an empty table would read as nobody being ill
        con.execute("DROP TABLE condition_occurrence")
    counts = {}
    for table in TABLE_ORDER:
        df = frames.get(table)
        if df is None or df.empty:
            counts[table] = 0
            continue
        cols = ", ".join(df.columns)
        con.register("_frame", df)
        con.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM _frame")
        con.unregister("_frame")
        counts[table] = len(df)
    return counts
