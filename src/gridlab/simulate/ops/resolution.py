"""Resolution: turning a request into an atomic transaction or a rejection.

Resolution implements game rules (validation, later, enforces engine
invariants). It never mutates authoritative state: it builds changes against a
projected copy and either returns a complete `Transaction` or a `Rejection`.

Key contracts (design Part IV):
  * one authoritative resolver per request type;
  * `context.resolve` applies registered rules for a (sub)request;
  * `context.add` accepts an already-canonical change and updates projection;
  * `context.reject` aborts the whole resolution.
"""

from dataclasses import dataclass, field
from typing import Callable, Mapping, NoReturn, Protocol

from gridlab.simulate.ops.change import Change
from gridlab.simulate.ops.request import Request
from gridlab.simulate.model.state import State, StateView
from gridlab.simulate.ops.projected import ProjectedState
from gridlab.simulate.ops.transaction import Cause, Transaction


@dataclass(frozen=True)
class Rejection:
    """An expected, non-error resolution result: the request did not apply."""

    code: str
    request: Request | None = None
    details: Mapping[str, object] = field(default_factory=dict)


class ResolutionRejected(Exception):
    """Internal control-flow signal carrying a `Rejection` up to `resolve`."""

    def __init__(self, rejection: Rejection):
        super().__init__(rejection.code)
        self.rejection = rejection


# A resolver interprets one request type, driving the context.
Resolver = Callable[["ResolutionContext", Request], None]


class ResolverRegistry:
    """Maps each request type to its single authoritative resolver."""

    def __init__(self) -> None:
        self._resolvers: dict[type, Resolver] = {}

    def register(self, request_type: type, resolver: Resolver) -> None:
        if request_type in self._resolvers:
            raise ValueError(
                f"resolver already registered for {request_type.__name__}"
            )

        self._resolvers[request_type] = resolver

    def get(self, request_type: type) -> Resolver:
        resolver = self._resolvers.get(request_type)

        if resolver is None:
            raise KeyError(
                f"no resolver registered for {request_type.__name__}"
            )

        return resolver


class TransactionBuilder:
    """Accumulates changes and maintains projected state during resolution."""

    def __init__(self, state: State):
        self._projected = ProjectedState(state)
        self._changes: list[Change] = []

    @property
    def state(self) -> StateView:
        return self._projected

    @property
    def changes(self) -> tuple[Change, ...]:
        return tuple(self._changes)

    def add(self, change: Change) -> None:
        # Applying immediately keeps projected state consistent for later rules.
        self._projected.apply(change)
        self._changes.append(change)

    def build(self, cause: Cause | None) -> Transaction:
        return Transaction(changes=tuple(self._changes), cause=cause)


class ResolutionContext(Protocol):
    """The controlled surface resolvers may use."""

    @property
    def state(self) -> StateView: ...

    @property
    def changes(self) -> tuple[Change, ...]: ...

    def resolve(self, request: Request) -> None: ...

    def add(self, change: Change) -> None: ...

    def reject(
        self,
        code: str,
        *,
        request: Request | None = None,
        **details: object,
    ) -> NoReturn: ...


class ResolutionContextImpl:
    """Concrete resolution context bound to a registry and a builder."""

    def __init__(self, registry: ResolverRegistry, builder: TransactionBuilder):
        self._registry = registry
        self._builder = builder

    @property
    def state(self) -> StateView:
        return self._builder.state

    @property
    def changes(self) -> tuple[Change, ...]:
        return self._builder.changes

    def resolve(self, request: Request) -> None:
        resolver = self._registry.get(type(request))
        resolver(self, request)

    def add(self, change: Change) -> None:
        self._builder.add(change)

    def reject(
        self,
        code: str,
        *,
        request: Request | None = None,
        **details: object,
    ) -> NoReturn:
        raise ResolutionRejected(
            Rejection(code=code, request=request, details=dict(details))
        )


def resolve(
    state: State,
    request: Request,
    registry: ResolverRegistry,
    cause: Cause | None = None,
) -> Transaction | Rejection:
    """Resolve one request into a transaction or a rejection.

    Nothing is committed here; on rejection the builder is simply discarded, so
    no rollback of authoritative state is ever needed.
    """

    builder = TransactionBuilder(state)
    context = ResolutionContextImpl(registry=registry, builder=builder)

    try:
        context.resolve(request)

    except ResolutionRejected as rejected:
        return rejected.rejection

    return builder.build(cause=cause)
