"""The tutorial's commands must stay valid as the command line changes."""
import argparse
import pathlib
import re
import shlex

from harmonifl import cli

TUTORIAL = pathlib.Path(__file__).parents[1] / "docs/20-tutorial.md"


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
