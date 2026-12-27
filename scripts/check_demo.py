"""Run locally on the open demo only. Keep all generated data private."""
import argparse
import csv
import gzip
import json
import pathlib
import subprocess
import sys

import duckdb

TABLES = ("hospital", "patient", "lab", "vitalPeriodic", "vitalAperiodic")


def complete_network(source, network):
    """Check the open demo's age-eligible stay roster locally without printing or exporting identifiers."""
    if (network / "SOURCE").read_text().strip() != "eicu":
        return False
    registry = json.loads((network / "registry.json").read_text())
    expected = {}
    with gzip.open(source / "patient.csv.gz", "rt", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            hospital, stay = int(row["hospitalid"]), int(row["patientunitstayid"])
            stays = expected.setdefault(hospital, set())
            # The OMOP adapter requires a year of birth. Keep the hospital even
            # when a row cannot supply it. The public "> 89" code is eligible.
            age = row["age"].strip()
            if not age:
                continue
            if age != "> 89" and not age.isdecimal():
                return False
            if stay in stays:
                return False
            stays.add(stay)
    if not expected or len(registry) != len(expected):
        return False
    for site in registry:
        hid = site["hospital_id"]
        db = pathlib.Path(site["db_path"]).resolve()
        if hid not in expected or not db.is_relative_to(network.resolve()) or not db.is_file():
            return False
        with duckdb.connect(str(db), read_only=True) as con:
            observed = con.execute("SELECT care_site_id, visit_detail_id FROM visit_detail").fetchall()
            if any(h != hid for h, _ in observed) or {s for _, s in observed} != expected[hid]:
                return False
            if len(observed) != len(expected[hid]):
                return False
            if con.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM visit_detail vd
                    LEFT JOIN person p USING (person_id)
                    LEFT JOIN visit_occurrence vo ON vd.visit_occurrence_id = vo.visit_occurrence_id
                    WHERE p.person_id IS NULL OR vo.person_id IS DISTINCT FROM vd.person_id)
            """).fetchone()[0]:
                return False
            for table in ("person", "visit_occurrence", "measurement", "death"):
                con.execute(f"SELECT 1 FROM {table} LIMIT 0")
        del expected[hid]
    return not expected


def validate(source, out):
    root = pathlib.Path(__file__).resolve().parents[1]
    if out.resolve().is_relative_to(root) or out.exists() or out.is_symlink():
        raise ValueError("Choose a new private output directory outside the repository")
    missing = [name for name in TABLES if not (source / (name + ".csv.gz")).is_file()]
    if missing:
        raise ValueError("Missing compressed tables: " + ", ".join(missing))
    out.mkdir(mode=0o700, parents=True)
    with (out / "adapter.log").open("w") as log:
        result = subprocess.run(["harmonifl", "harmonize-eicu", "--eicu-dir", str(source),
                                 "--out", str(out), "--min-stays", "1"],
                                stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        return False
    try:
        return complete_network(source, out / "network")
    except (OSError, ValueError, KeyError, TypeError, csv.Error, duckdb.Error) as exc:
        # Database/parser errors may quote input values.
        with (out / "adapter.log").open("a") as log:
            print("Output verification failed:", type(exc).__name__, file=log)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    ok = validate(args.source, args.out)
    print("Demo adapter passed" if ok else "Demo failed. Inspect adapter.log locally.")
    sys.exit(0 if ok else 1)
