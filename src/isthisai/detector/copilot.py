"""Detector for the GitHub Copilot agent harness.

GitHub Copilot sets COPILOT_CLI=1 and COPILOT_AGENT_SESSION_ID in the
commands it runs. It also leaves processes whose executables or command
lines identify the Copilot CLI or agent supervisor.
"""

import re
from collections.abc import Mapping

from isthisai.detector import AgentDetector, ExpectedValue, _check_variable


class CopilotDetector(AgentDetector):
    """Detect the GitHub Copilot harness in the environment and process table."""

    name = "GitHub Copilot"

    #: Environment variables the harness sets, as (variable, expected
    #: value) pairs; see :data:`ExpectedValue` for the matching rules.
    variables: tuple[tuple[str, ExpectedValue], ...] = (
        ("COPILOT_CLI", "1"),
        ("COPILOT_AGENT_SESSION_ID", None),
    )

    #: Process patterns that identify a GitHub Copilot process; a pattern
    #: must fully match the process name, a command line token, or the
    #: basename of a command line token.
    process_patterns: tuple[re.Pattern[str], ...] = (
        re.compile("copilot"),
        re.compile("copilot-agent-supervisor"),
        re.compile("copilotd-sandbox"),
    )

    def detect_environment(self, env: Mapping[str, str]) -> bool:
        """Return True when any GitHub Copilot variable is set in env."""
        matches = [
            _check_variable(env, variable, expected, self.name)
            for variable, expected in self.variables
        ]
        return any(matches)
