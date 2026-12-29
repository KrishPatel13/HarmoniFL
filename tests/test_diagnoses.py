"""Diagnoses on their way from a hospital's own entries to its OMOP database. Synthetic data only."""
import duckdb
import pandas as pd
import pytest

from harmonifl import network, synth
from harmonifl.adapters import eicu, fhir
from harmonifl.diagnoses import DIAGNOSES, groups_of
from harmonifl.omop import create_node_db, insert, load_source_to_concept_map
from harmonifl.vocab import Vocabulary

# Entries as eICU writes them, and the groups a reader of the entry would expect. Written by hand, not from the code.
ENTRIES = [
    ("785.52, R65.21", "cardiovascular|shock / hypotension|septic shock", {"sepsis", "shock"}),
    ("785.51, R57.0", "cardiovascular|shock / hypotension|cardiogenic shock", {"shock"}),
    ("995.90", "cardiovascular|shock / hypotension|signs and symptoms of sepsis (SIRS)", set()),
    ("507.0, J69.0", "pulmonary|respiratory failure|pulmonary aspiration", {"pneumonia"}),
    ("493.90, J45", "pulmonary|disorders of the airways|asthma / bronchospasm", set()),
    ("410.71, I21.4", "cardiovascular|chest pain / ASHD|acute coronary syndrome|acute myocardial infarction "
     "(no ST elevation)", {"heart_attack", "coronary_artery_disease"}),
    ("428.1, 402.91, I11.0, I50.1", "cardiovascular|ventricular disorders|acute pulmonary edema|due to hypertension",
     {"heart_failure", "hypertension"}),
    ("427.81, R00.1", "cardiovascular|arrhythmias|bradycardia|sinus", {"arrhythmia"}),
    ("785.0, R00.0", "cardiovascular|arrhythmias|sinus tachycardia", set()),
    ("427.5, I46.9", "cardiovascular|cardiac arrest|cardiac arrest", set()),
    ("416.8, I27.2", "pulmonary|disorders of vasculature|pulmonary hypertension", set()),
    ("852.20, S06.5", "neurologic|trauma - CNS|intracranial injury|with subdural hematoma", set()),
    ("403.90, I12.9", "renal|disorder of kidney|chronic kidney disease|due to hypertension",
     {"chronic_kidney_disease", "hypertension"}),
    ("790.6, R73.9", "endocrine|glucose metabolism|hyperglycemia", set()),
    ("533.90, K27.9", "gastrointestinal|GI bleeding / PUD|peptic ulcer disease", set()),
    ("070.51, B17.1", "gastrointestinal|hepatic disease|viral hepatitis|hepatitis C", {"liver_disease"}),
    # Without a code, the heading decides, unless the diagnosis is only suspected.
    ("", "endocrine|glucose metabolism|diabetes mellitus|Type II", {"diabetes"}),
    ("", "cardiovascular|chest pain / ASHD|coronary artery disease", {"coronary_artery_disease"}),
    ("", "pulmonary|respiratory failure|failure to wean", {"respiratory_failure"}),
    ("", "pulmonary|respiratory failure|acute respiratory failure|suspected", set()),
    ("", "cardiovascular|shock / hypotension|hypotension / pressor dependent", set()),
    ("", "pulmonary|disorders of vasculature|pulmonary hypertension", set()),
]


@pytest.mark.parametrize("codes,heading,groups", ENTRIES)
def test_entries_belong_to_the_groups_a_reader_expects(codes, heading, groups):
    assert set(groups_of(codes, heading)) == groups


def test_each_kind_of_code_is_enough_and_only_the_start_of_it_counts():
    for codes, heading, groups in ENTRIES[:2] + ENTRIES[3:7] + ENTRIES[12:13]:
        nine = ", ".join(c for c in codes.split(", ") if c[0].isdigit())
        ten = ", ".join(c for c in codes.split(", ") if not c[0].isdigit())
        assert set(groups_of(nine, "")) == set(groups_of(ten, "")) == groups, heading
    assert groups_of("I50", "") == groups_of("I50.33", "") == ("heart_failure",)
    assert groups_of("I5", "") == groups_of("142.80", "") == ()  # 428 is inside 142.80, but it doesn't start it


def test_every_group_has_its_own_concept():
    vocab = Vocabulary()
    ids = [vocab.diagnosis_id(key) for key in DIAGNOSES]
    assert len(set(ids)) == len(DIAGNOSES) == 16 and min(ids) > max(vocab.unit_id("%"), vocab.measure_id("mbp"))
    table = vocab.concept_table().set_index("concept_id")
    assert table.loc[vocab.diagnosis_id("stroke")].tolist() == [
        "Cerebrovascular accident", "Condition", "SNOMED", "230690007", "S"]


def test_athena_gives_diagnoses_their_standard_ids(tmp_path):
    vocab = Vocabulary()
    (tmp_path / "CONCEPT.csv").write_text("concept_id\tvocabulary_id\tconcept_code\tstandard_concept\n"
                                          "132797\tSNOMED\t91302008\tS\n")
    missing = vocab.load_athena(tmp_path / "CONCEPT.csv")
    assert vocab.diagnosis_id("sepsis") == 132797 and ("SNOMED", "27942005") in missing


def _entries(patient, *rows):
    """A diagnosis table: (row number of the stay in `patient`, minutes after ICU admission, codes, heading)."""
    return pd.DataFrame([(patient.patientunitstayid.iloc[i], minutes, heading, codes)
                         for i, minutes, codes, heading in rows], columns=eicu.COLUMNS["diagnosis"])


def test_one_row_for_each_group_of_an_entry(tables):
    vocab = Vocabulary()
    node = synth.split_by_hospital(tables)[1]
    node["diagnosis"] = _entries(node["patient"], (0, 30, "785.52, R65.21", "septic shock"), (0, -60, None, "anemia"),
                                 (2, 90, None, "endocrine|glucose metabolism|diabetes mellitus"))
    out = eicu.to_omop(node, vocab, load_source_to_concept_map(vocab))
    rows, stays = out["condition_occurrence"], out["visit_detail"]
    concept = {vocab.diagnosis_id(k): k for k in DIAGNOSES}
    assert [concept.get(c) for c in rows.condition_concept_id] == ["sepsis", "shock", None, "diabetes"]
    assert rows.condition_source_value.tolist()[1:3] == ["septic shock", "anemia"]
    assert rows.condition_occurrence_id.tolist() == [1, 2, 3, 4]
    stay = stays.set_index("visit_detail_id").loc[rows.visit_detail_id]
    assert (rows.person_id.values == stay.person_id.values).all()
    assert (rows.visit_occurrence_id.values == stay.visit_occurrence_id.values).all()
    minutes = (rows.condition_start_datetime.values - stay.visit_detail_start_datetime.values) / pd.Timedelta(minutes=1)
    assert minutes.tolist() == [30, 30, -60, 90]


def test_fhir_hospitals_end_up_with_the_same_diagnoses(tables):
    from fhir.resources.R4B.condition import Condition
    vocab = Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    node = synth.split_by_hospital(tables)[1]
    sent = fhir.render(node, stcm)
    for resource in sent["Condition"][:100]:
        Condition.model_validate(resource)
    systems = {c["code"]: c["system"] for r in sent["Condition"] for c in r["code"].get("coding", [])}
    assert systems["038.9"] == fhir.ICD9 and systems["A41.9"] == systems["E10.1"] == fhir.ICD10
    assert any("coding" not in r["code"] for r in sent["Condition"])  # eICU leaves some without a code
    a = eicu.to_omop(node, vocab, stcm)["condition_occurrence"]
    b = fhir.to_omop(sent, vocab, stcm, care_site_id=1)["condition_occurrence"]
    assert len(a) > 100 and (a.condition_concept_id != 0).mean() > 0.8
    pd.testing.assert_frame_equal(a, b, check_dtype=False)


def test_only_confirmed_fhir_diagnoses_linked_to_an_icu_stay_belong_to_one(tables):
    vocab = Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    sent = fhir.render(synth.split_by_hospital(tables)[1], stcm)
    first = next(r for r in sent["Condition"] if r["code"].get("coding"))

    def status(code):
        return {"verificationStatus": {"coding": [{"code": code}]}}
    hospital = next(e["id"] for e in sent["Encounter"] if "partOf" not in e)
    other = {"code": {"coding": [{"system": "http://snomed.info/sct", "code": "038"}], "text": "038"}}
    sent["Condition"] = [first, {**first, **status("refuted")}, {**first, **status("entered-in-error")},
                         {**first, **status("provisional")},
                         {k: v for k, v in first.items() if k != "verificationStatus"},
                         {**first, "encounter": {"reference": f"Encounter/{hospital}"}}, {**first, **other},
                         {**first, "onsetDateTime": "2001-02-03T04:05:06+00:00"}]
    rows = fhir.to_omop(sent, vocab, stcm, care_site_id=1)["condition_occurrence"]
    groups = len(groups_of(", ".join(c["code"] for c in first["code"]["coding"]), ""))
    assert len(rows) == 4 * groups + 1  # confirmed, no status, hospital stay and onset; and one with another code system
    assert rows.visit_detail_id.isna().sum() == groups
    assert (rows.condition_concept_id == 0).sum() == 1
    assert str(rows.condition_start_datetime.iloc[-1]) == "2001-02-03 04:05:06"


def test_a_hospital_without_diagnoses_has_no_table_for_them(tables, tmp_path):
    """An empty table would read as nobody being ill."""
    without = {k: v for k, v in tables.items() if k != "diagnosis"}
    has = "SELECT count(*) FROM information_schema.tables WHERE table_name = 'condition_occurrence'"
    synth.write_eicu_tables(tables, tmp_path / "with")
    synth.write_eicu_tables(without, tmp_path / "without")
    built = [(network.build_network(tables, tmp_path / "a"), 1), (network.build_network(without, tmp_path / "b"), 0),
             (network.build_network_from_eicu(tmp_path / "with", tmp_path / "c", min_stays=1), 1),
             (network.build_network_from_eicu(tmp_path / "without", tmp_path / "d", min_stays=1), 0)]
    for infos, expected in built:
        for i in infos:
            with duckdb.connect(i.db_path, read_only=True) as con:
                assert con.execute(has).fetchone() == (expected,), i


def test_real_data_path_keeps_codes_as_text(tables, tmp_path):
    """DuckDB reads a column that starts with thousands of numbers as numbers, which would turn 038.90 into 38.9."""
    t = {k: v[v.hospitalid == 1] if "hospitalid" in v and k != "hospital" else v for k, v in tables.items()}
    stay = t["patient"].iloc[[0]]
    t["diagnosis"] = pd.concat([_entries(stay, (0, 5, "038.90", "sepsis"))] * 30_000, ignore_index=True)
    synth.write_eicu_tables(t, tmp_path / "eicu")
    info, = network.build_network_from_eicu(tmp_path / "eicu", tmp_path / "net", min_stays=1)
    with duckdb.connect(info.db_path, read_only=True) as con:
        found = con.execute("SELECT DISTINCT concept_name FROM condition_occurrence JOIN concept "
                            "ON concept_id = condition_concept_id").fetchall()
    assert found == [("Sepsis",)]


def test_synthetic_hospitals_have_every_diagnosis(tables):
    d = tables["diagnosis"].fillna({"icd9code": ""})
    groups = {g for codes, heading in zip(d.icd9code, d.diagnosisstring) for g in groups_of(codes, heading)}
    assert groups == set(DIAGNOSES)
    stays = tables["patient"].assign(any=tables["patient"].patientunitstayid.isin(d.patientunitstayid))
    assert stays.groupby("hospitalid")["any"].mean().between(0.5, 0.99).all()  # none of them records every stay's


def test_an_empty_list_of_diagnoses_still_makes_a_table(tables, tmp_path):
    vocab = Vocabulary()
    stcm = load_source_to_concept_map(vocab)
    node = synth.split_by_hospital(tables)[1]
    node["diagnosis"] = node["diagnosis"].iloc[:0]
    con = create_node_db(tmp_path / "x.duckdb", vocab, stcm)
    assert insert(con, eicu.to_omop(node, vocab, stcm))["condition_occurrence"] == 0
    assert con.execute("SELECT count(*) FROM condition_occurrence").fetchone() == (0,)
    con.close()
    assert fhir.to_omop(fhir.render(node, stcm), vocab, stcm, care_site_id=1)["condition_occurrence"].empty
