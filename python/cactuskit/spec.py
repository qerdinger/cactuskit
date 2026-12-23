"""
Declarative building blocks used by ``cactuize`` / ``cactuize_controller``:
entry points, exit points, resources and optimizer settings.

Every builder returns a small immutable value that serializes to the
language-neutral form consumed by the Cactus platform.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Binding:
    """An entry or exit point declaration."""
    kind: str
    params: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "params": dict(self.params)}


# Entry points ---------------------------------------------------------------

def http(method: str, path: str = "/") -> Binding:
    return Binding("http", {"method": method.upper(), "path": path})

def graphql(query: Optional[str] = None, mutation: Optional[str] = None) -> Binding:
    if (query is None) == (mutation is None):
        raise ValueError("graphql() needs exactly one of query= or mutation=")
    return Binding("graphql", {"query": query} if query else {"mutation": mutation})

def cli(command: str) -> Binding:
    return Binding("cli", {"command": command})

def kafka(topic: str) -> Binding:
    return Binding("kafka", {"topic": topic})

def cron(schedule: str) -> Binding:
    return Binding("cron", {"schedule": schedule})

def grpc(method: str) -> Binding:
    return Binding("grpc", {"method": method})

def webhook(target: str) -> Binding:
    return Binding("webhook", {"target": target})

def queue(name: str) -> Binding:
    return Binding("queue", {"name": name})

# Exit points ----------------------------------------------------------------

def response() -> Binding:
    return Binding("response")

def function(name: str) -> Binding:
    return Binding("function", {"name": name})


# Resources and optimizer ----------------------------------------------------

@dataclass(frozen=True)
class Resources:
    cpu: Optional[str] = None
    memory: Optional[str] = None
    timeout: Optional[str] = None
    max_concurrency: Optional[int] = None
    pin: Tuple[str, ...] = ()

    def to_dict(self) -> dict:
        d = {k: v for k, v in (
            ("cpu", self.cpu), ("memory", self.memory),
            ("timeout", self.timeout), ("max_concurrency", self.max_concurrency),
        ) if v is not None}
        if self.pin:
            d["pin"] = list(self.pin)
        return d


OPTIMIZE_MODES = ("disable", "observe", "suggest", "auto")


@dataclass(frozen=True)
class Optimize:
    mode: str = "suggest"
    memory: Optional[Tuple[str, str]] = None
    warm: Optional[Tuple[int, int]] = None

    def __post_init__(self):
        if self.mode not in OPTIMIZE_MODES:
            raise ValueError(f"optimize mode must be one of {OPTIMIZE_MODES}, got {self.mode!r}")

    def to_dict(self) -> dict:
        d: dict = {"mode": self.mode}
        if self.memory:
            d["memory"] = list(self.memory)
        if self.warm:
            d["warm"] = list(self.warm)
        return d


# Network --------------------------------------------------------------------

NETWORK_MODES = ("isolated", "scoped", "full")


@dataclass(frozen=True)
class Network:
    mode: str = "isolated"
    functions: Tuple[str, ...] = ()
    hosts: Tuple[str, ...] = ()

    def __post_init__(self):
        if self.mode not in NETWORK_MODES:
            raise ValueError(f"network mode must be one of {NETWORK_MODES}, got {self.mode!r}")


def scoped(functions: Optional[List[str]] = None, hosts: Optional[List[str]] = None) -> Network:
    return Network("scoped", tuple(functions or ()), tuple(hosts or ()))
