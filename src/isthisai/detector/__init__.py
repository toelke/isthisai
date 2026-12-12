"""Interfaces and registry for agent harness detectors.

Every agent harness that isthisai can detect has its own detector module
in this package.
Each detector implements :class:`AgentDetector` with two checks: the
environment variables the harness sets in the commands it runs, and
the harness identifiers it leaves in the process table.
"""

import logging
import os
import re
from abc import ABC, abstractmethod
from collections.abc import Mapping

from isthisai.processes import ProcessInfo

logger = logging.getLogger("isthisai")

#: The expected value of an environment variable.
#: ``None`` matches any non-empty value, a string compares
#: case-insensitively, and a compiled regular expression must fully
#: match the value, with the case sensitivity given by its flags.
ExpectedValue = str | re.Pattern[str] | None


class AgentDetector(ABC):
    """Interface that every agent harness detector implements.

    A detector is a pair of checks over the two detection inputs, the
    environment variables and the process table.
    Both checks support regex matching: environment variables through
    their expected value, and processes through the detector's process
    patterns.
    """

    #: The name the detection reports for this harness.
    name: str

    #: True for fallback detectors, which are only tested when no
    #: specific detector matched.
    #: Fallback detectors are listed last in the registry.
    fallback: bool = False

    #: Compiled regular expressions that identify a harness in the
    #: process table.
    #: A pattern matches when it fully matches the process name, a
    #: command line token, or the basename of a command line token,
    #: with the case sensitivity given by its own flags.
    #: The default :meth:`detect_process` checks these patterns and
    #: reports no match when this tuple is empty, without iterating
    #: the table.
    process_patterns: tuple[re.Pattern[str], ...] = ()

    @abstractmethod
    def detect_environment(self, env: Mapping[str, str]) -> bool:
        """Scan the environment for variables set by this harness.

        Args:
            env: The environment to inspect.

        Returns:
            True when at least one matching variable is set.
        """

    def detect_process(self, processes: Mapping[int, ProcessInfo]) -> bool:
        """Search the process table for this harness's process patterns.

        A detector whose harness leaves no identifiers in the process
        table keeps :attr:`process_patterns` empty; this method then
        reports no match without iterating the table.

        Args:
            processes: The ancestor chain of the process under test, in
                walk order (the process itself first).

        Returns:
            True when any of the processes identifies as this harness.
        """
        if not self.process_patterns:
            return False
        matches = [
            _check_process(process, self._matches_pattern, self.name)
            for process in processes.values()
        ]
        return any(matches)

    def _matches_pattern(self, process: ProcessInfo) -> bool:
        """Return True when any process pattern matches the process."""
        tokens = process.cmdline.split()
        targets = [process.name]
        targets.extend(tokens)
        targets.extend(os.path.basename(token) for token in tokens)
        return any(
            pattern.fullmatch(target)
            for pattern in self.process_patterns
            for target in targets
        )


def _check_variable(
    env: Mapping[str, str], variable: str, expected: ExpectedValue, name: str
) -> bool:
    """Log and report one environment variable check.

    A variable matches when it is set to a non-empty value that
    satisfies ``expected``, as described for :data:`ExpectedValue`.
    """
    value = env.get(variable)
    if value is None or value == "":
        logger.debug("environment variable %s is not set", variable)
        return False
    if expected is None or _matches_value(expected, value):
        logger.debug(
            "environment variable %s=%s matches %s", variable, value, name
        )
        return True
    logger.debug(
        "environment variable %s=%s does not match %s", variable, value, name
    )
    return False


def _matches_value(expected: str | re.Pattern[str], value: str) -> bool:
    """Return True when ``value`` satisfies the expected value.

    A string compares case-insensitively.
    A compiled regular expression must fully match the value, with the
    case sensitivity given by its own flags.
    """
    if isinstance(expected, re.Pattern):
        return expected.fullmatch(value) is not None
    return value.casefold() == expected.casefold()


def _check_process(
    process: ProcessInfo, matches, name: str
) -> bool:
    """Log one process check and report whether it identified a match."""
    if matches(process):
        logger.debug(
            "process %d (%s) matched: %s", process.pid, process.name, name
        )
        return True
    logger.debug("process %d (%s) did not match", process.pid, process.name)
    return False


from isthisai.detector.copilot import CopilotDetector  # noqa: E402
from isthisai.detector.goose import GooseDetector  # noqa: E402
from isthisai.detector.generic import GenericAgentDetector  # noqa: E402
from isthisai.detector.opencode import OpenCodeDetector  # noqa: E402
from isthisai.detector.pi import PiDetector  # noqa: E402

#: All detectors, in the order they are applied.
DETECTORS: tuple[AgentDetector, ...] = (
    CopilotDetector(),
    OpenCodeDetector(),
    PiDetector(),
    GooseDetector(),
    GenericAgentDetector(),
)

__all__ = ["AgentDetector", "DETECTORS"]
