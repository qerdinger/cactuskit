"""Resources, optimizer and network settings of a function."""

from dataclasses import dataclass
from typing import List, Optional, Tuple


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

NETWORK_MODES = ("isolated", "scoped", "cactus", "full")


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
