"""B5 CLI gate — the 13-group CLI shell wires up and its metadata commands run.

The end-to-end ``run`` parity is exercised by ``test_b5_gate_aspen`` (slow); here we assert the
CLI *structure*: the command groups are registered, ``run`` exists, and a metadata command
that reads the core pipeline (``version``) works without a workspace.
"""

from __future__ import annotations

from typer.testing import CliRunner

from bikescore_app.bna.cli import app

runner = CliRunner()


def test_cli_lists_all_command_groups() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for group in ("city", "run", "scenario", "dataset", "export", "osm", "rules", "stage", "validate"):
        assert group in result.output, f"missing CLI group {group!r}"


def test_run_group_has_commands() -> None:
    result = runner.invoke(app, ["run", "--help"])
    assert result.exit_code == 0


def test_version_command_reads_core_pipeline() -> None:
    """``version`` lists a STAGE_VERSION for every core pipeline stage (no workspace needed)."""
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    for stage in ("parse", "stress", "connectivity", "neighborhood"):
        assert stage in result.output, f"stage {stage!r} not listed by `version`"


def test_web_command_registered() -> None:
    result = runner.invoke(app, ["web", "--help"])
    assert result.exit_code == 0
