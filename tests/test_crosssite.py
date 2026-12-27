import gzip
from harmonifl.share import crosssite_count


def test_overlap_is_per_person_with_suppression(tmp_path):
    source = tmp_path / "site's files"
    source.mkdir()
    for n, expected in [(0, "0"), (1, "<11"), (10, "<11"), (11, "11")]:
        with gzip.open(source / "patient.csv.gz", "wt") as stream:
            stream.write("uniquepid,hospitalid\n,1\n,2\n ,1\n ,2\n01,1\n1,2\n1,2\n1, \n")
            for i in range(n):
                stream.write(f"p{i},1\np{i},2\np{i},3\n")
        assert crosssite_count(source) == expected


def test_cli_reports_one_aggregate_for_distinct_hospitals(tmp_path, capsys):
    from harmonifl.cli import main

    # The same patient can contribute repeated stays at the same or different sites.
    with gzip.open(tmp_path / "patient.csv.gz", "wt") as stream:
        stream.write("uniquepid,hospitalid\nonly,1\nonly,1\n")
        for i in range(12):
            stream.write(f"demo{i},1\n demo{i} , 1\ndemo{i},2\ndemo{i},3\n")
    main(["crosssite-check", "--eicu-dir", str(tmp_path)])
    assert capsys.readouterr().out == "patients with stays at more than one hospital: 12\n"
