"""
Triggers, which start a function. Every builder returns a small immutable value that
serializes to the language-neutral form consumed by the Cactus platform.

``http``, ``websocket``, ``cron``, ``queue`` and ``webhook`` work today. The others are reserved: a deploy with one fails.
A destination, ``queue`` or ``function``, is where the result of a Run goes.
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

def cron(schedule: str, timezone: Optional[str] = None) -> Binding:
    """Runs the function on a schedule such as "0 3 * * *", in UTC unless a time zone such as "Europe/Paris" is given."""
    return Binding("cron", {"schedule": schedule, **({"timezone": timezone} if timezone else {})})

def grpc(method: str) -> Binding:
    return Binding("grpc", {"method": method})

def webhook(provider: str, secret: str, path: str = "/") -> Binding:
    """
    Runs the function for what another service sends to POST ``path``, below the function's name, once its signature is checked.

    ``provider`` is "github", "stripe" or "standard" (https://www.standardwebhooks.com), and ``secret`` the *name* of
    the environment variable that has the secret. The function takes those it wants of ``payload``, ``event`` and ``delivery``.
    """
    return Binding("webhook", {"provider": provider, "secret": secret, "path": path})

def queue(name: str) -> Binding:
    """Runs the function for what is put in a queue, see ``cactus.enqueue``. Also a destination."""
    return Binding("queue", {"name": name})

# Destinations ----------------------------------------------------------------

def response() -> Binding:
    return Binding("response")

def function(name: str) -> Binding:
    """A function of the same project and environment."""
    return Binding("function", {"name": name})
