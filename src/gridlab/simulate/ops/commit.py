"""Commit: applying a validated transaction atomically.

Commit assumes validation has passed. It computes the delta against pre-commit
state, then applies every change, updating derived indexes as it goes. It never
invokes reactions or mechanics -- those run afterward, off the returned delta.
"""

from gridlab.simulate.ops.delta import StateDelta, compute_delta
from gridlab.simulate.model.state import State
from gridlab.simulate.ops.apply import apply_change
from gridlab.simulate.ops.transaction import Transaction


def commit(state: State, transaction: Transaction) -> StateDelta:
    """Apply a validated transaction and return its state delta."""

    # Compute the delta first: destroyed/removed old positions are only
    # readable before the changes are applied.
    delta = compute_delta(state, transaction)

    for change in transaction.changes:
        apply_change(state, change)

    return delta
