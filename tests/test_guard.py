import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("guard", pathlib.Path(__file__).parents[1] / "scripts/check_no_data.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def test_guard_blocks_data_files():
    assert guard.offending(["data/patient.csv.gz", "runs/x/omop.duckdb", "vitalPeriodic.parquet"])
    assert not guard.offending(["harmonifl/fl.py", "README.md", "harmonifl/mappings/source_to_concept_map.csv"])
