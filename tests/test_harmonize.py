import duckdb
import numpy as np
import pandas as pd

from harmonifl import synth
from harmonifl.adapters import eicu, fhir
from harmonifl.omop import load_source_to_concept_map
from harmonifl.vocab import Vocabulary


def test_generator_is_deterministic_and_eicu_shaped(tables):
    again = synth.generate(synth.SynthConfig(seed=3, regions={"Midwest": 2, "South": 2, "West": 1},
                                             n_unknown_region=0, stays_per_hospital=(150, 250)))
    pd.testing.assert_frame_equal(tables["lab"], again["lab"])
    assert {"patientunitstayid", "uniquepid", "hospitalid", "hospitaldischargestatus"} <= set(tables["patient"])
    last = tables["patient"].groupby("uniquepid").cumcount(ascending=False) == 0
    assert not (tables["patient"].hospitaldischargestatus.eq("Expired") & ~last).any()


def test_unmapped_measurement_keeps_raw_value_without_canonical_unit():
    keys = pd.Series([None, "glucose"], index=[4, 9])
    values = pd.Series([7.0, 7.0], index=keys.index)
    units = pd.Series(["mmol/L", "mmol/L"], index=keys.index)
    converted, canonical = eicu.normalize_values(keys, values, units)
    assert converted.loc[4] == 7.0 and pd.isna(canonical.loc[4])
    assert np.isclose(converted.loc[9], 7.0 * 18.016) and canonical.loc[9] == "mg/dL"


def test_si_units_are_converted(tables):
    vocab, stcm = Vocabulary(), load_source_to_concept_map(Vocabulary())
    si = synth.generate(synth.SynthConfig(seed=3, regions={"Midwest": 1}, n_unknown_region=0,
                                          si_unit_hospital_rate=1.0, stays_per_hospital=(150, 160)))
    node = synth.split_by_hospital(si)[1]
    m = eicu.to_omop(node, vocab, stcm)["measurement"]
    creat = m[m.measurement_source_value == "creatinine"]
    assert (creat.unit_source_value == "umol/L").all()
    raw = creat.value_source_value.astype(float)
    np.testing.assert_allclose(creat.value_as_number, raw / 88.42)
    assert (creat.unit_concept_id == vocab.unit_id("mg/dL")).all()


def test_fhir_path_equals_eicu_path(tables):
    vocab = Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    node = synth.split_by_hospital(tables)[1]
    res = fhir.render(node, stcm, local_codes=True)
    assert any(o["status"] == "entered-in-error" for o in res["Observation"])
    a = fhir.to_omop(res, vocab, stcm, care_site_id=1)["measurement"]
    b = eicu.to_omop(node, vocab, stcm)["measurement"]
    key = ["person_id", "measurement_concept_id", "measurement_datetime"]
    a, b = a.sort_values(key).reset_index(drop=True), b.sort_values(key).reset_index(drop=True)
    assert (a[key].values == b[key].values).all()
    np.testing.assert_allclose(a.value_as_number, b.value_as_number)


def test_fhir_resources_validate_as_r4(tables):
    from fhir.resources.R4B.encounter import Encounter
    from fhir.resources.R4B.observation import Observation
    from fhir.resources.R4B.patient import Patient
    stcm = load_source_to_concept_map(Vocabulary())
    res = fhir.render(synth.split_by_hospital(tables)[2], stcm)
    for cls, rtype in ((Patient, "Patient"), (Encounter, "Encounter"), (Observation, "Observation")):
        for r in res[rtype][:100]:
            cls.model_validate(r)


def test_athena_swap(tmp_path):
    vocab = Vocabulary()
    rows = [(3016723, "LOINC", "2160-0", "S"), (8840, "UCUM", "mg/dL", "S")]
    pd.DataFrame(rows, columns=["concept_id", "vocabulary_id", "concept_code", "standard_concept"]).to_csv(
        tmp_path / "CONCEPT.csv", sep="\t", index=False)
    missing = vocab.load_athena(tmp_path / "CONCEPT.csv")
    assert vocab.measure_id("creatinine") == 3016723 and vocab.unit_id("mg/dL") == 8840
    assert ("LOINC", "2345-7") in missing  # not in the fake file: keeps its local id


def test_node_dbs_hold_only_their_hospital(network):
    for i in network:
        con = duckdb.connect(i.db_path, read_only=True)
        assert con.execute("SELECT count(DISTINCT care_site_id) FROM visit_detail").fetchone()[0] == 1
        con.close()


def test_harmonize_eicu_directory_like_physionet(tables, tmp_path):
    """The real-data path: one eICU-style directory -> staged Parquet -> one OMOP DB per hospital."""
    from harmonifl import cohort
    from harmonifl.network import build_network_from_eicu
    synth.write_eicu_tables(tables, tmp_path / "eicu")
    infos = build_network_from_eicu(tmp_path / "eicu", tmp_path / "net", min_stays=1)
    assert len(infos) == tables["hospital"].shape[0]
    con = duckdb.connect(infos[0].db_path, read_only=True)
    df = cohort.build(con, Vocabulary())
    assert len(df) > 50 and df.label.isin([0, 1]).all()


def test_real_path_keeps_only_study_labs_and_hourly_vitals(tables, tmp_path):
    from harmonifl.network import build_network_from_eicu
    t = {k: v.copy() for k, v in tables.items()}
    extra = t["lab"].head(50).assign(labname="troponin - I")  # out-of-scope lab name
    t["lab"] = pd.concat([t["lab"], extra])
    t["lab"].loc[t["lab"].index[:20], "labmeasurenamesystem"] = None  # missing units, as in real eICU
    synth.write_eicu_tables(t, tmp_path / "eicu")
    infos = build_network_from_eicu(tmp_path / "eicu", tmp_path / "net", min_stays=1)
    con = duckdb.connect(infos[0].db_path, read_only=True)
    names = {r[0] for r in con.execute("SELECT DISTINCT measurement_source_value FROM measurement").fetchall()}
    assert "troponin - I" not in names
    off_grid = con.execute("""
        SELECT count(*) FROM measurement m JOIN visit_detail v USING (visit_detail_id)
        WHERE m.measurement_source_value = 'heartrate'
          AND date_diff('minute', v.visit_detail_start_datetime, m.measurement_datetime) % 60 <> 0""").fetchone()[0]
    assert off_grid == 0  # vitals binned to hourly medians relative to ICU admission
    assert con.execute("SELECT count(*) FROM measurement WHERE unit_concept_id = 0 "
                       "AND measurement_concept_id <> 0").fetchone()[0] == 0
