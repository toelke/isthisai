"""Tests for the detector interface, registry, and matching rules."""

import re

import pytest

from isthisai.detector import (
    DETECTORS,
    AgentDetector,
    ExpectedValue,
    _check_variable,
)
from isthisai.detector.generic import GenericAgentDetector
from isthisai.processes import ProcessInfo


def test_agent_detector_is_abstract():
    with pytest.raises(TypeError):
        AgentDetector()


def test_registry_lists_every_detector():
    assert [detector.name for detector in DETECTORS] == [
        "GitHub Copilot",
        "OpenCode",
        "Pi",
        "goose",
        "ai-agent",
    ]


def test_registry_detectors_implement_the_interface():
    for detector in DETECTORS:
        assert isinstance(detector, AgentDetector)


def test_registry_detectors_have_unique_names():
    names = [detector.name for detector in DETECTORS]
    assert len(names) == len(set(names))


def test_generic_detector_detects_only_environment_variables():
    generic = GenericAgentDetector()
    assert generic.detect_environment({"AGENT": "1"}) is True
    assert generic.detect_environment({"AI_AGENT": "new-agent"}) is True
    assert generic.detect_environment({"AGENT": ""}) is False
    assert generic.detect_environment({}) is False
    table = {100: ProcessInfo(100, 1, "opencode", "opencode serve")}
    assert generic.detect_process(table) is False


def test_expected_none_matches_any_non_empty_value():
    assert _check_variable({"X": "whatever"}, "X", None, "h") is True
    assert _check_variable({"X": ""}, "X", None, "h") is False
    assert _check_variable({}, "X", None, "h") is False


def test_expected_string_compares_case_insensitively():
    assert _check_variable({"X": "needle"}, "X", "needle", "h") is True
    assert _check_variable({"X": "Needle"}, "X", "needle", "h") is True
    assert _check_variable({"X": "a needle"}, "X", "needle", "h") is False
    assert _check_variable({"X": "needles"}, "X", "needle", "h") is False


def test_expected_regex_must_fully_match():
    pattern = re.compile("needle-\\d+")
    assert _check_variable({"X": "needle-42"}, "X", pattern, "h") is True
    assert _check_variable({"X": "a needle-42"}, "X", pattern, "h") is False
    assert _check_variable({"X": "needle-42 "}, "X", pattern, "h") is False
    assert _check_variable({"X": "needle-x"}, "X", pattern, "h") is False


def test_expected_regex_respects_its_own_flags():
    plain = re.compile("needle-\\d+")
    assert _check_variable({"X": "NEEDLE-42"}, "X", plain, "h") is False
    insensitive = re.compile("needle-\\d+", re.IGNORECASE)
    assert _check_variable({"X": "NEEDLE-42"}, "X", insensitive, "h") is True


class _RegexDetector(AgentDetector):
    """A detector that matches a versioned marker with a regex."""

    name = "needle"

    variables: tuple[tuple[str, ExpectedValue], ...] = (
        ("NEEDLE_VERSION", re.compile("needle-\\d+")),
    )

    def detect_environment(self, env):
        matches = [
            _check_variable(env, variable, expected, self.name)
            for variable, expected in self.variables
        ]
        return any(matches)

    def detect_process(self, processes):
        return False


def test_a_detector_can_use_a_regex_expected_value():
    detector = _RegexDetector()
    assert detector.detect_environment({"NEEDLE_VERSION": "needle-1"}) is True
    assert detector.detect_environment({"NEEDLE_VERSION": "needle-a"}) is False


class _PatternDetector(AgentDetector):
    """A detector that identifies its harness by process patterns."""

    name = "needle"

    process_patterns: tuple[re.Pattern[str], ...] = (
        re.compile("needle-\\d+"),
    )

    def detect_environment(self, env):
        return False


def test_process_patterns_match_names_and_basenames():
    detector = _PatternDetector()
    table = {1: ProcessInfo(1, 0, "needle-42", "")}
    assert detector.detect_process(table) is True
    table = {1: ProcessInfo(1, 0, "node", "node /usr/local/bin/needle-42")}
    assert detector.detect_process(table) is True


def test_process_patterns_match_command_line_tokens():
    detector = _PatternDetector()
    detector.process_patterns = (re.compile(".*needle-42.*"),)
    cmdline = "node /usr/lib/node_modules/needle-42/index.js"
    table = {1: ProcessInfo(1, 0, "node", cmdline)}
    assert detector.detect_process(table) is True


def test_process_patterns_require_a_full_match():
    detector = _PatternDetector()
    table = {1: ProcessInfo(1, 0, "vim", "vim needle.md")}
    assert detector.detect_process(table) is False


def test_process_patterns_respect_their_own_flags():
    detector = _PatternDetector()
    table = {1: ProcessInfo(1, 0, "NEEDLE-42", "")}
    assert detector.detect_process(table) is False
    insensitive = re.compile("needle-\\d+", re.IGNORECASE)
    detector.process_patterns = (insensitive,)
    assert detector.detect_process(table) is True


def test_a_detector_without_patterns_matches_no_process():
    detector = _PatternDetector()
    detector.process_patterns = ()
    table = {1: ProcessInfo(1, 0, "needle-42", "needle-42")}
    assert detector.detect_process(table) is False
