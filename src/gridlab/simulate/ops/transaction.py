"""Transactions and causal metadata.

A `Transaction` is an atomic collection of resolved changes with one meaning
everywhere: these concrete changes will commit together or not at all.

`Cause` is optional provenance that supports debugging, reaction-chain traces,
replay, and cycle diagnostics without a separate event system (design Part IX).
"""

from dataclasses import dataclass, field

from gridlab.simulate.ops.change import Change
from gridlab.simulate.model.ids import EntityId


@dataclass(frozen=True, order=True)
class TransactionId:
    """A monotonically increasing id assigned at commit time."""

    value: int


@dataclass(frozen=True)
class Cause:
    """Why a transaction happened."""

    kind: str
    actor: EntityId | None = None
    parent_transaction_id: TransactionId | None = None
    rule: str | None = None
    request_type: str | None = None


@dataclass(frozen=True)
class Transaction:
    """An atomic collection of canonical changes."""

    changes: tuple[Change, ...]
    cause: Cause | None = None
