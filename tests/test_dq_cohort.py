import duckdb
import pytest

from harmonifl import dq, synth
from harmonifl.network import build_network
from harmonifl.vocab import Vocabulary


def test_labels_match_ground_truth(frames, tables):
    truth = tables["_truth"].set_index("patientunitstayid")
    for df in frames.values():
        assert (truth.loc[df.visit_detail_id, "died"].values == df.label.astype(bool).values).all()
        assert df.person_id.is_unique  # first stay only => one row per patient


def test_clean_network_passes_gate(network):
    vocab = Vocabulary()
    ref = sum(dq.reference_contribution(duckdb.connect(i.db_path, read_only=True)) for i in network)
    for i in network:
        con = duckdb.connect(i.db_path, read_only=True)
        assert dq.gate(dq.local_checks(con, vocab) + dq.reference_checks(con, ref))["passed"]


@pytest.mark.parametrize("fault,check", [("temp_fahrenheit", "value_plausibility_worst_measure"),
                                         ("creat_unit_mislabel", "value_plausibility_worst_measure"),
                                         ("local_lab_names", "mapping_coverage_codes"),
                                         ("label_drift", "ward_death_share_vs_network")])
def test_faults_fail_the_gate(tables, tmp_path, fault, check):
    infos = build_network(synth.inject_fault(tables, 1, fault), tmp_path, fhir_regions=())
    vocab = Vocabulary()
    ref = sum(dq.reference_contribution(duckdb.connect(i.db_path, read_only=True)) for i in infos)
    con = duckdb.connect(infos[0].db_path, read_only=True)
    result = dq.gate(dq.local_checks(con, vocab) + dq.reference_checks(con, ref))
    failed = {c["name"] for c in result["checks"] if not c["passed"]}
    assert not result["passed"] and check in failed
