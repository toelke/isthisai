"""Tests for the GitHub Copilot detector."""

import pytest

from isthisai.detector.copilot import CopilotDetector
from isthisai.processes import ProcessInfo

detector = CopilotDetector()


def test_detector_name():
    assert detector.name == "GitHub Copilot"


@pytest.mark.parametrize(
    "env",
    [
        {"COPILOT_CLI": "1"},
        {"COPILOT_AGENT_SESSION_ID": "05bbb8784fc441e49c796c0f3582b6fd"},
    ],
)
def test_matching_environment(env):
    assert detector.detect_environment(env) is True


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"COPILOT_CLI": ""},
        {"COPILOT_CLI": "0"},
        {"COPILOT_CLI": "One"},
        {"COPILOT_AGENT_SESSION_ID": ""},
        {"COPILOT_CLI_PATH": "/usr/local/bin/copilot"},
    ],
)
def test_unmatching_environment(env):
    assert detector.detect_environment(env) is False


@pytest.mark.parametrize(
    ("name", "cmdline"),
    [
        ("copilot", "copilot --server"),
        ("MainThread", "/root/.cache/copilot/bin/copilot --server"),
        ("copilot-agent-supervisor", "copilot-agent-supervisor run"),
        ("copilotd-sandbox", "copilotd-sandbox --workspace /tmp/work"),
    ],
)
def test_matching_process(name, cmdline):
    table = {100: ProcessInfo(100, 1, name, cmdline)}
    assert detector.detect_process(table) is True


@pytest.mark.parametrize(
    ("name", "cmdline"),
    [
        ("python", "python app.py"),
        ("bash", "bash -c true"),
        ("vim", "vim copilot.md"),
        ("copilotfoo", "copilotfoo run"),
    ],
)
def test_unmatching_process(name, cmdline):
    table = {100: ProcessInfo(100, 1, name, cmdline)}
    assert detector.detect_process(table) is False
