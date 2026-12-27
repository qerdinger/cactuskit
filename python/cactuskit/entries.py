"""
Triggers, which start a function. Every builder returns a small immutable value that
serializes to the language-neutral form consumed by the Cactus platform.

Only ``http`` and ``websocket`` work today. The others are reserved: a deploy with one fails.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass(frozen=True)
class Binding:
    """A trigger or a destination."""
    kind: str
    params: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "params": dict(self.params)}


# Triggers ---------------------------------------------------------------

def http(method: str, path: str = "/") -> Binding:
    return Binding("http", {"method": method.upper(), "path": path})

def websocket(path: str = "/") -> Binding:
    return Binding("websocket", {"path": path})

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

# Destinations ----------------------------------------------------------------

def response() -> Binding:
    return Binding("response")

def function(name: str) -> Binding:
    return Binding("function", {"name": name})
