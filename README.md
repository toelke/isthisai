# `isthisai` (Is This AI?)

A Python library and CLI that detects whether the current process runs in the context of an agentic coding harness.

## What's this for?

`isthisai` hides rather complicated heuristics in a simple library function call, which tells you with reasonable accuracy whether it's being invoked in the context of a coding agent harness or not.

You might use this

* in a Git `commit-msg` hook, to ensure that an agent-created commit includes `Assisted-by` or `Generated-by` in the commit message.
* in conditional test cases, so you can run them only if your agent invokes your test suite.
* anywhere in your own code, in case you want it to behave differently when run inside or outside an agent harness.

## Installation

In a venv:

```bash
pip install isthisai
```

With `pipx`:

```bash
pipx install isthisai
```

Requires Python 3.10 or newer.
The runtime dependencies are `click` and `psutil`.

## Command line

`isthisai` (or its alias, `is-this-ai`) reports whether it was invoked from an AI agent harness.
It is also available as a Python module, and `python -m isthisai` behaves identically to `isthisai`.

| Exit code | Meaning                                    |
|-----------|--------------------------------------------|
| 0         | Invoked by an AI agent harness             |
| 1         | Not invoked by an AI agent harness         |
| >=2       | Error, such as an unreadable process table |

By default, the command is silent, to be least intrusive in a shell script:

```console
$ isthisai
$ echo $?
0
```

With `-v` or `--verbose`, the checks performed and the detected harnesses are logged to stderr at INFO level.
`--debug` additionally logs every individual test performed and heuristic applied at DEBUG level.

```console
$ isthisai -v
INFO: checking environment variables for OpenCode
INFO: checking the process table for OpenCode
INFO: detected agent harness: OpenCode
```

By default, detection stops at the first harness that matches.
With `-a` or `--all`, every known agent is tested and all matches are reported.

By default, both detection modes run, and the environment is scanned first.
Pass `-m` or `--mode` to select the detection modes and their order:

* `-m env`: scan environment variables only.
* `-m proc`: scan the process table only.
* `-m proc -m env`: run both modes, process table first.
* `-m env -m proc`: run both modes in the normal order (the same as not passing `-m` at all).

Every option can also be set through an environment variable.
The command line overrides the environment.

| Option           | Variable           | Value                                |
|------------------|--------------------|--------------------------------------|
| `-a`/`--all`     | `ISTHISAI_ALL`     | a truthy value such as `1` or `true` |
| `-m`/`--mode`    | `ISTHISAI_MODE`    | the mode names, whitespace-separated |
| `-v`/`--verbose` | `ISTHISAI_VERBOSE` | a truthy value such as `1` or `true` |
| `--debug`        | `ISTHISAI_DEBUG`   | a truthy value such as `1` or `true` |

A falsy value such as `0` or `false` leaves the option off.
`ISTHISAI_MODE="proc env"` is equivalent to `-m proc -m env`.

## Python API

```python
from isthisai import is_this_ai

if is_this_ai():
    print("Hello, agent.")
```

`is_this_ai()` returns `True` when the current process runs in the context of an AI agent harness and `False` otherwise.
Error conditions, such as an unreadable process table, raise `isthisai.IsThisAiError`.

`is_this_ai()` accepts a `loglevel` parameter with the values understood by `logging.setLevel()`, defaulting to `logging.WARNING`.
The logger is named `isthisai`.
The checks performed and the detected harnesses are logged at INFO level, and every individual test performed and heuristic applied at DEBUG level:

```python
import logging

from isthisai import is_this_ai

if is_this_ai(loglevel=logging.DEBUG):
    print("Hello, agent.")
```

To see which harnesses matched, call `isthisai.detect()`:

```python
from isthisai import detect

result = detect()
print(result.is_ai, result.harnesses)  # True ("OpenCode",)
```

By default, `detect()` stops at the first harness that matches.
Pass `all=True` to test every known agent; `is_this_ai()` accepts the same parameter.

Both functions accept a `modes` parameter that selects the detection modes and their order, using the same values as the `-m`/`--mode` option.
By default, both modes run, environment first.

## How it works

Detection combines two inputs:

1. Environment variables that agent harnesses set in the commands they run.
2. Known harness identifiers in the process table, found by walking the parent chain of the current process.

A match in either input counts as detection.
By default, the environment is scanned first, and the process table only for the detectors that the environment did not identify.
Detection stops at the first harness that matches.
The generic `AGENT` and `AI_AGENT` indicators are tested only as a fallback, when no specific harness is detected.

### Environment variables

| Harness  | Variable              | Matching value        |
|----------|-----------------------|-----------------------|
| OpenCode | `OPENCODE`            | `1`                   |
| OpenCode | `OPENCODE_SESSION_ID` | the session id        |
| OpenCode | `AI_AGENT`            | `opencode`            |
| Goose    | `GOOSE_TERMINAL`      | `1`                   |
| Goose    | `AGENT`               | `goose`               |
| Goose    | `AGENT_SESSION_ID`    | the session id        |
| Pi       | `AI_AGENT`            | `pi`                  |
| Pi       | `PI_CODING_AGENT`     | `true`                |
| Pi       | `PI_SESSION_ID`       | the session id        |
| Pi       | `PI_SESSION_FILE`     | the session file path |
| GitHub Copilot | `COPILOT_CLI`   | `1`                   |
| GitHub Copilot | `COPILOT_AGENT_SESSION_ID` | the session id |
| any      | `AGENT`               | any non-empty value   |
| any      | `AI_AGENT`            | any non-empty value   |

The `Matching value` column describes what the value of a variable must be for the harness to match.
Matches can be for any non-empty value, case-insensitive string comparison, or a regular expression.

Variables that a user sets to *configure* a harness (like `GOOSE_PROVIDER` or `PI_OFFLINE`) are deliberately not used: they do not prove that a command runs inside a harness.

### Process table

The parent chain of the current process is walked and every process in it is checked for known harness identifiers:

| Harness  | Identifiers                                                                                                                               |
|----------|-------------------------------------------------------------------------------------------------------------------------------------------|
| OpenCode | executable name `opencode`, or a name starting with `opencode-`                                                                           |
| Goose    | executable name `goose`                                                                                                                   |
| Pi       | executable name `pi`, a command line containing `pi-coding-agent`, or a script named `pi` run by a JS interpreter (`node`, `bun`, `deno`) |
| GitHub Copilot | executable name `copilot`, `copilot-agent-supervisor`, or `copilotd-sandbox`, or the Copilot CLI executable in a command line |

Process identifiers can be regular expressions, which must fully match the process name, a command line token, or the basename of a command line token, with the case sensitivity given by their flags.
Only ancestors of the current process are considered, so a harness that runs elsewhere on the same host does not count.

The process table is read with [psutil](https://pypi.org/project/psutil/): the walk starts at the current process and follows `Process.parent()` up to the first ancestor that no longer exists or cannot be read.
Fields that cannot be read degrade to empty values instead of failing the whole read.

## Supported harnesses

| Name     | Repository                                                  | Reference docs                                                 |
|----------|-------------------------------------------------------------|----------------------------------------------------------------|
| OpenCode | [anomalyco/opencode](https://github.com/anomalyco/opencode) | [opencode.ai](https://opencode.ai/docs) |
| Goose    | [aaif-goose/goose](https://github.com/aaif-goose/goose)     | [goose-docs.ai](https://goose-docs.ai/)                        |
| Pi       | [earendil-works/pi](https://github.com/earendil-works/pi)   | [pi.dev](https://pi.dev/docs/latest)                           |
| GitHub Copilot | [github/copilot-cli](https://github.com/github/copilot-cli) | [GitHub Copilot CLI docs](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli) |

## Limitations

* Detection relies on markers that the harnesses document or ship today.
  A harness that removes its markers may go undetected.
* Generic markers such as `AGENT` can produce a false positive if a non-harness process sets them.

## License

Copyright 2026 Florian Haas and contributors (see [CONTRIBUTORS.md](CONTRIBUTORS.md))

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

<http://www.apache.org/licenses/LICENSE-2.0>

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
