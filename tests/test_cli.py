"""Tests for the command line interface."""

import inspect
import logging
import os
import runpy
import shutil
import subprocess
import sys

import pytest
from click.testing import CliRunner

import isthisai
from isthisai import ProcessTableError
from isthisai import cli as cli_module
from isthisai.processes import ProcessInfo


@pytest.fixture()
def clean_env(monkeypatch):
    """Replace os.environ with a known-clean environment."""
    monkeypatch.setattr(os, "environ", {"HOME": "/home/user"})


def _runner():
    """Return a runner that keeps stdout and stderr separate."""
    if "mix_stderr" in inspect.signature(CliRunner.__init__).parameters:
        return CliRunner(mix_stderr=False)
    return CliRunner()


def _patch_table(monkeypatch, table):
    monkeypatch.setattr("isthisai.detection.read_process_table", lambda: table)


def _plain_table():
    pid = os.getpid()
    return {pid: ProcessInfo(pid, 0, "python", "python -m pytest")}


def test_cli_exits_zero_in_harness_and_is_silent(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 0
    assert result.output == ""
    assert result.stderr == ""
    assert caplog.records == []


def test_cli_exits_one_outside_a_harness_and_is_silent(
    clean_env, monkeypatch, caplog
):
    _patch_table(monkeypatch, _plain_table())
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 1
    assert result.output == ""
    assert result.stderr == ""
    assert caplog.records == []


def test_cli_verbose_logs_detected_harness(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, ["-v"])
    assert result.exit_code == 0
    assert "detected agent harness: OpenCode" in caplog.text
    assert any(r.levelno == logging.INFO for r in caplog.records)
    assert "INFO: checking environment variables for OpenCode" in result.stderr
    assert "INFO: detected agent harness: OpenCode" in result.stderr
    assert "checking the process table for OpenCode" not in result.stderr


def test_cli_verbose_logs_missing_harness(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, _plain_table())
    result = _runner().invoke(cli_module.main, ["--verbose"])
    assert result.exit_code == 1
    assert "no agent harness detected" in caplog.text
    assert "INFO: no agent harness detected" in result.stderr


def test_cli_debug_logs_every_test(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, ["--debug"])
    assert result.exit_code == 0
    debug = [r.getMessage() for r in caplog.records if r.levelno == logging.DEBUG]
    info = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert "environment variable OPENCODE=1 matches OpenCode" in debug
    # Detection stopped at the first match: no later detector was tested.
    assert not any("GOOSE_TERMINAL" in m for m in debug)
    # The process table check is skipped for the OpenCode match.
    assert "checking the process table for OpenCode" not in info
    assert "DEBUG: environment variable OPENCODE=1 matches OpenCode" in result.stderr
    assert "INFO: detected agent harness: OpenCode" in result.stderr


def test_cli_stops_at_the_first_match_by_default(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "PI_CODING_AGENT", "true")
    result = _runner().invoke(cli_module.main, ["-v"])
    assert result.exit_code == 0
    assert "INFO: detected agent harness: OpenCode" in result.stderr.splitlines()


def test_cli_all_reports_every_match(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "PI_CODING_AGENT", "true")
    result = _runner().invoke(cli_module.main, ["-a", "-v"])
    assert result.exit_code == 0
    assert "INFO: detected agent harness: OpenCode, Pi" in result.stderr.splitlines()


def test_cli_debug_overrides_verbose(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, ["-v", "--debug"])
    assert result.exit_code == 0
    assert any(r.levelno == logging.DEBUG for r in caplog.records)


def test_cli_exits_two_on_process_table_error(clean_env, monkeypatch):
    def _boom():
        raise ProcessTableError("unable to read the process table")

    monkeypatch.setattr("isthisai.detection.read_process_table", _boom)
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 2
    assert "unable to read the process table" in result.stderr


def test_cli_exits_two_on_unexpected_error(clean_env, monkeypatch):
    def _boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(cli_module, "is_this_ai", _boom)
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 2
    assert "boom" in result.stderr


def _opencode_table():
    pid = os.getpid()
    return {
        50: ProcessInfo(50, 1, "opencode", "opencode serve"),
        100: ProcessInfo(100, 50, "bash", "bash -c true"),
        pid: ProcessInfo(pid, 100, "python", "python -m pytest"),
    }


def test_cli_mode_env_only_ignores_processes(clean_env, monkeypatch):
    _patch_table(monkeypatch, _opencode_table())
    result = _runner().invoke(cli_module.main, ["-m", "env"])
    assert result.exit_code == 1


def test_cli_mode_proc_only_ignores_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, ["-m", "proc"])
    assert result.exit_code == 1


def test_cli_mode_proc_only_uses_processes(clean_env, monkeypatch):
    _patch_table(monkeypatch, _opencode_table())
    result = _runner().invoke(cli_module.main, ["-m", "proc"])
    assert result.exit_code == 0


def test_cli_reversed_modes_check_processes_first(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    result = _runner().invoke(cli_module.main, ["-m", "proc", "-m", "env", "-v"])
    assert result.exit_code == 0
    lines = result.stderr.splitlines()
    assert lines.index("INFO: checking the process table for OpenCode") < lines.index(
        "INFO: checking environment variables for OpenCode"
    )


def test_cli_mode_env_proc_behaves_like_the_default(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    default = _runner().invoke(cli_module.main, ["-v"])
    explicit = _runner().invoke(cli_module.main, ["-m", "env", "-m", "proc", "-v"])
    assert explicit.exit_code == default.exit_code == 0
    assert explicit.stderr == default.stderr


def test_cli_all_option_comes_from_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "PI_CODING_AGENT", "true")
    monkeypatch.setitem(os.environ, "ISTHISAI_ALL", "1")
    result = _runner().invoke(cli_module.main, ["-v"])
    assert result.exit_code == 0
    assert "INFO: detected agent harness: OpenCode, Pi" in result.stderr.splitlines()


def test_cli_mode_option_comes_from_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_MODE", "proc")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 1


def test_cli_mode_option_accepts_multiple_values(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_MODE", "proc env")
    result = _runner().invoke(cli_module.main, ["-v"])
    assert result.exit_code == 0
    lines = result.stderr.splitlines()
    assert lines.index("INFO: checking the process table for OpenCode") < lines.index(
        "INFO: checking environment variables for OpenCode"
    )


def test_cli_verbose_option_comes_from_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_VERBOSE", "1")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 0
    assert "INFO: detected agent harness: OpenCode" in result.stderr


def test_cli_debug_option_comes_from_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_DEBUG", "1")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 0
    assert "DEBUG: environment variable OPENCODE=1 matches OpenCode" in result.stderr


def test_cli_debug_env_var_wins_over_verbose_env_var(clean_env, monkeypatch, caplog):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_VERBOSE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_DEBUG", "1")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 0
    assert any(r.levelno == logging.DEBUG for r in caplog.records)


def test_cli_falsy_env_values_leave_the_defaults(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "PI_CODING_AGENT", "true")
    monkeypatch.setitem(os.environ, "ISTHISAI_ALL", "false")
    monkeypatch.setitem(os.environ, "ISTHISAI_VERBOSE", "0")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 0
    assert result.stderr == ""


def test_cli_command_line_overrides_the_environment(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_MODE", "proc")
    result = _runner().invoke(cli_module.main, ["-m", "env", "-v"])
    assert result.exit_code == 0
    assert "INFO: checking environment variables for OpenCode" in result.stderr
    assert "checking the process table for OpenCode" not in result.stderr


def test_cli_loglevel_command_line_overrides_the_environment(
    clean_env, monkeypatch, caplog
):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "OPENCODE", "1")
    monkeypatch.setitem(os.environ, "ISTHISAI_DEBUG", "1")
    result = _runner().invoke(cli_module.main, ["-v"])
    assert result.exit_code == 0
    assert not any(r.levelno == logging.DEBUG for r in caplog.records)
    assert any(r.levelno == logging.INFO for r in caplog.records)


def test_cli_rejects_an_invalid_all_value(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "ISTHISAI_ALL", "bogus")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 2
    assert "not a valid boolean" in result.stderr


def test_cli_rejects_an_invalid_mode_value(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    monkeypatch.setitem(os.environ, "ISTHISAI_MODE", "bogus")
    result = _runner().invoke(cli_module.main, [])
    assert result.exit_code == 2
    assert "not one of" in result.stderr


def test_main_module_invokes_the_cli_with_the_program_name(monkeypatch):
    calls = []

    def _fake(prog_name=None):
        calls.append(prog_name)

    monkeypatch.setattr("isthisai.cli.main", _fake)
    runpy.run_module("isthisai.__main__", run_name="__main__")
    assert calls == ["isthisai"]


def test_cli_rejects_an_unknown_mode(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    result = _runner().invoke(cli_module.main, ["-m", "bogus"])
    assert result.exit_code == 2
    assert "Invalid value" in result.stderr


def test_cli_help_lists_all_options(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    result = _runner().invoke(cli_module.main, ["--help"])
    assert result.exit_code == 0
    assert "-a, --all" in result.output
    assert "-m, --mode" in result.output
    assert "-v, --verbose" in result.output
    assert "--debug" in result.output
    assert "env var: ISTHISAI_ALL" in result.output
    assert "env var: ISTHISAI_MODE" in result.output
    assert "ISTHISAI_VERBOSE" in result.output
    assert "env var: ISTHISAI_DEBUG" in result.output


def test_cli_version(clean_env, monkeypatch):
    _patch_table(monkeypatch, {})
    result = _runner().invoke(cli_module.main, ["--version"])
    assert result.exit_code == 0
    assert f"version {isthisai.__version__}" in result.output


def test_program_name_falls_back_outside_a_click_context():
    assert cli_module._program_name() == "isthisai"


@pytest.mark.parametrize("name", ["isthisai", "is-this-ai"])
def test_scripts_report_their_invoked_name(name):
    script = shutil.which(name)
    if script is None:
        pytest.skip(f"the {name} script is not on PATH")
    version = subprocess.run([script, "--version"], capture_output=True, text=True)
    assert version.returncode == 0
    assert version.stdout == f"{name}, version {isthisai.__version__}\n"
    help_text = subprocess.run([script, "--help"], capture_output=True, text=True)
    assert help_text.returncode == 0
    assert f"Usage: {name}" in help_text.stdout


@pytest.mark.parametrize("args", [[], ["-v"], ["--help"], ["--version"]])
def test_python_minus_m_behaves_like_the_cli(args):
    script = shutil.which("isthisai")
    if script is None:
        pytest.skip("the isthisai script is not on PATH")
    as_module = subprocess.run(
        [sys.executable, "-m", "isthisai", *args],
        capture_output=True,
        text=True,
    )
    as_script = subprocess.run([script, *args], capture_output=True, text=True)
    assert as_module.returncode == as_script.returncode
    assert as_module.stdout == as_script.stdout
    assert as_module.stderr == as_script.stderr
