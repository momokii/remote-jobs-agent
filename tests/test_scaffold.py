"""Scaffold tests; V0 behavior tests are added with each task."""

from remote_jobs_agent import __version__
from remote_jobs_agent.cli import build_parser, main


def test_package_version() -> None:
    assert __version__ == "0.1.0"


def test_parser_shape() -> None:
    parser = build_parser()
    assert parser.prog == "remote-jobs-agent"


def test_main_runs(capsys) -> None:
    assert main([]) == 0
    assert "Dry-run remote job" in capsys.readouterr().out
