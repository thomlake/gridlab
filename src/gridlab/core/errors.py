"""Engine exception hierarchy.

An *invalid agent action* (walking into a wall, interacting with nothing) is NOT
an error: it produces an ordinary ``StepResult``. The exceptions here signal
configuration or engine faults that should halt execution deterministically.
"""

from __future__ import annotations


class GridlabError(Exception):
    """Base class for all engine errors."""


class InvalidScenarioError(GridlabError):
    """A scenario or instance is malformed or references unknown names."""


class RuleExecutionError(GridlabError):
    """A rule failed, or a cascade exceeded its configured bounds."""


class InvariantViolation(GridlabError):
    """A committed world state violated a structural invariant."""


class ReplayMismatchError(GridlabError):
    """Replaying an action sequence diverged from the recorded state hashes."""
