import pytest
from scripts.check_demo import validate


def test_demo_needs_all_tables_and_fresh_output(tmp_path):
    with pytest.raises(ValueError, match="vitalPeriodic"):
        validate(tmp_path, tmp_path / "new")
    with pytest.raises(ValueError, match="new private"):
        validate(tmp_path, tmp_path)
