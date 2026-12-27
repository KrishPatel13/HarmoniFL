import pytest
from pathlib import Path
from runpy import run_path

_script = run_path(str(Path(__file__).resolve().parents[1] / "scripts/check_demo.py"))
validate = _script["validate"]


def test_demo_needs_all_tables_and_fresh_output(tmp_path):
    with pytest.raises(ValueError, match="vitalPeriodic"):
        validate(tmp_path, tmp_path / "new")
    with pytest.raises(ValueError, match="new private"):
        validate(tmp_path, tmp_path)


def test_complete_network_checks_eligible_stays_and_people(tmp_path):
    import gzip
    import json
    import duckdb

    verify = _script["complete_network"]
    net = tmp_path / "network"
    net.mkdir()
    (net / "SOURCE").write_text("eicu")
    db = net / "omop.duckdb"
    with gzip.open(tmp_path / "patient.csv.gz", "wt") as f:
        f.write("hospitalid,patientunitstayid,age\n42,1,> 89\n42,2,\n42,3,32\n")
    registry = [{"hospital_id": 42, "db_path": str(db)}]
    (net / "registry.json").write_text(json.dumps(registry))
    assert not verify(tmp_path, net)
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE TABLE visit_detail AS SELECT 42 care_site_id, 1 visit_detail_id, "
                    "10 person_id, 11 visit_occurrence_id")
        con.execute("CREATE TABLE person AS SELECT 10 person_id")
        con.execute("CREATE TABLE visit_occurrence AS SELECT 10 person_id, 11 visit_occurrence_id")
        for name in ("measurement", "death"):
            con.execute(f"CREATE TABLE {name}(id INTEGER)")
    assert not verify(tmp_path, net)
    with duckdb.connect(str(db)) as con:
        con.execute("INSERT INTO visit_detail VALUES (42,3,10,11)")
    assert verify(tmp_path, net)
    with duckdb.connect(str(db)) as con:
        con.execute("DELETE FROM person")
    assert not verify(tmp_path, net)
