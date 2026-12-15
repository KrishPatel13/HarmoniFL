"""Assemble a simulated hospital network: per-hospital source files -> per-hospital OMOP DB.

Each hospital directory holds only that hospital's rows. Hospitals in `fhir_regions` expose
FHIR R4 NDJSON instead of eICU tables (one of them also uses local lab codes), so the
federation is heterogeneous in *format* while ground truth is preserved.
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import asdict, dataclass

import duckdb
import pandas as pd

from . import synth
from .adapters import eicu, fhir
from .omop import create_node_db, insert, load_source_to_concept_map
from .vocab import Vocabulary


@dataclass
class NodeInfo:
    hospital_id: int
    region: str  # "Unassigned" when eICU has no region
    teaching: bool
    beds: str
    source_format: str  # "eicu" | "fhir"
    db_path: str


def build_network(tables: dict[str, pd.DataFrame], workdir: str | pathlib.Path,
                  fhir_regions: tuple[str, ...] = ("West",), vocab: Vocabulary | None = None) -> list[NodeInfo]:
    workdir = pathlib.Path(workdir)
    vocab = vocab or Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    hospitals = tables["hospital"].set_index("hospitalid")
    infos, local_code_site_done = [], False
    for hid, node_tables in synth.split_by_hospital(tables).items():
        h = hospitals.loc[hid]
        region = h.region if isinstance(h.region, str) else "Unassigned"
        raw = workdir / f"h{hid:03d}" / "raw"
        if region in fhir_regions:
            fmt = "fhir"
            fhir.write_ndjson(fhir.render(node_tables, stcm, local_codes=not local_code_site_done, seed=hid), raw)
            local_code_site_done = True
            frames = fhir.to_omop(fhir.read_ndjson(raw), vocab, stcm, care_site_id=hid)
        else:
            fmt = "eicu"
            synth.write_eicu_tables(node_tables, raw)
            frames = eicu.to_omop(synth.read_eicu_tables(raw), vocab, stcm)
        db = workdir / f"h{hid:03d}" / "omop.duckdb"
        con = create_node_db(db, vocab, stcm)
        insert(con, frames)
        con.close()
        infos.append(NodeInfo(int(hid), region, bool(h.teachingstatus), str(h.numbedscategory), fmt, str(db)))
    (workdir / "registry.json").write_text(json.dumps([asdict(i) for i in infos], indent=1))
    (workdir / "SOURCE").write_text("synthetic")
    return infos


def load_registry(workdir: str | pathlib.Path) -> list[NodeInfo]:
    return [NodeInfo(**d) for d in json.loads((pathlib.Path(workdir) / "registry.json").read_text())]


def build_network_from_eicu(eicu_dir: str | pathlib.Path, workdir: str | pathlib.Path,
                            min_stays: int = 100, max_offset_min: int = 2880) -> list[NodeInfo]:
    """Real eICU-CRD (or the open demo) -> one OMOP DB per hospital. RUN THIS LOCALLY ONLY.

    The big tables are first staged to Parquet (first 48 h only, via DuckDB, streaming), then each
    hospital is converted separately so the whole database never sits in memory. Staged files are
    derived credentialed data: keep them out of git and away from any online service.
    """
    eicu_dir, workdir = pathlib.Path(eicu_dir), pathlib.Path(workdir)
    stage = workdir / "staging"
    stage.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    stcm_names = load_source_to_concept_map(Vocabulary())
    labs = ", ".join("'" + x.replace("'", "''") + "'" for x in
                     stcm_names[stcm_names.source_vocabulary_id == "EICU_LAB"].source_code)
    src = lambda name: f"read_csv('{eicu_dir / (name + '.csv.gz')}', header=true)"  # noqa: E731
    window = f"BETWEEN -1440 AND {max_offset_min}"
    hourly = ", ".join(f"median({c}) AS {c}" for c in eicu.VITAL_PERIODIC)
    queries = {
        "hospital": f"SELECT * FROM {src('hospital')}",
        "patient": f"SELECT * FROM {src('patient')}",
        # Only the study's lab panel is in scope; other lab names never enter the OMOP node.
        "lab": f"SELECT patientunitstayid, labresultoffset, labname, labresult, labmeasurenamesystem "
               f"FROM {src('lab')} WHERE labresultoffset {window} AND labname IN ({labs})",
        # eICU stores 5-minute vitals; hourly medians keep full-database staging laptop-sized.
        "vitalPeriodic": f"SELECT patientunitstayid, (observationoffset // 60) * 60 AS observationoffset, {hourly} "
                         f"FROM {src('vitalPeriodic')} WHERE observationoffset {window} GROUP BY 1, 2",
        "vitalAperiodic": f"SELECT patientunitstayid, observationoffset, "
                          f"{', '.join(eicu.VITAL_APERIODIC)} FROM {src('vitalAperiodic')} "
                          f"WHERE observationoffset {window}",
    }
    for name, sql in queries.items():
        con.execute(f"COPY ({sql}) TO '{stage / (name + '.parquet')}' (FORMAT parquet)")
    sizes = con.execute(f"SELECT hospitalid, count(*) FROM '{stage / 'patient.parquet'}' GROUP BY 1").fetchall()
    vocab = Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    infos = []
    for hid, n in sorted(sizes):
        if n < min_stays:
            continue
        q = lambda sql: con.execute(sql).df()  # noqa: E731
        stays = f"(SELECT patientunitstayid FROM '{stage / 'patient.parquet'}' WHERE hospitalid = {hid})"
        tables = {"hospital": q(f"SELECT * FROM '{stage / 'hospital.parquet'}' WHERE hospitalid = {hid}"),
                  "patient": q(f"SELECT * FROM '{stage / 'patient.parquet'}' WHERE hospitalid = {hid}")}
        for name in ("lab", "vitalPeriodic", "vitalAperiodic"):
            tables[name] = q(f"SELECT * FROM '{stage / (name + '.parquet')}' WHERE patientunitstayid IN {stays}")
        for df in tables.values():
            df.columns = [c.lower() for c in df.columns]
        h = tables["hospital"].iloc[0]
        db = workdir / f"h{hid:03d}" / "omop.duckdb"
        node = create_node_db(db, vocab, stcm)
        insert(node, eicu.to_omop(tables, vocab, stcm))
        node.close()
        region = h.region if isinstance(h.region, str) and h.region else "Unassigned"
        infos.append(NodeInfo(int(hid), region, str(h.teachingstatus).lower() in ("true", "t", "1"),
                              str(h.numbedscategory), "eicu", str(db)))
    (workdir / "registry.json").write_text(json.dumps([asdict(i) for i in infos], indent=1))
    (workdir / "SOURCE").write_text("eicu")
    return infos
