"""The tutorial's commands must stay valid as the command line changes, and the runbook must give the
preflight's real defaults."""
import argparse
import pathlib
import re
import shlex

import pytest

from harmonifl import cli

TUTORIAL = pathlib.Path(__file__).parents[1] / "docs/20-tutorial.md"
RUNBOOK = pathlib.Path(__file__).parents[1] / "docs/12-real-eicu-runbook.md"


class Parsed(Exception):
    pass


def test_tutorial_commands_parse(monkeypatch):
    text = TUTORIAL.read_text()
    code = "\n".join(re.findall(r"```bash\n(.*?)```", text, re.S))
    commands = [shlex.split(line, comments=True)[1:] for line in code.splitlines() if line.startswith("harmonifl ")]
    assert len(commands) >= 6
    parse = argparse.ArgumentParser.parse_args

    def stop_after_parsing(self, *args):
        raise Parsed(parse(self, *args))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", stop_after_parsing)
    for argv in commands:
        try:
            cli.main(argv)
        except Parsed:
            continue
        except SystemExit as stop:  # --help exits 0; an unknown command or flag exits 2
            assert stop.code == 0, argv
    for path in re.findall(r"scripts/\S+?\.(?:sh|py)", text):
        assert (TUTORIAL.parents[1] / path).exists(), path


def test_runbook_gives_the_preflights_measured_defaults(monkeypatch):
    parse = argparse.ArgumentParser.parse_args

    def stop_after_parsing(self, *args):
        raise Parsed(parse(self, *args))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", stop_after_parsing)
    with pytest.raises(Parsed) as parsed:
        cli.main(["preflight-eicu", "--eicu-dir", "eicu", "--out", "out"])
    a = parsed.value.args[0]
    text = RUNBOOK.read_text()
    step0 = next(line for line in text.splitlines() if line.startswith("0. `harmonifl preflight-eicu"))
    assert f"has {a.min_free_gib:g} GiB free" in step0 and f"has {a.min_memory_gib:g} GiB of memory" in step0
    assert "placeholder" not in step0 and "#what-the-preflight-asks-for" in step0
    asks = text.split("### What the preflight asks for", 1)[1].split("\n## ", 1)[0]
    assert f"{a.min_free_gib:g} GiB of free disk and {a.min_memory_gib:g} GiB of memory" in asks
