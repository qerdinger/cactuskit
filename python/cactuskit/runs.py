"""What a function can know about the Run it works for."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

__all__ = ["Run", "current_run"]


@dataclass(frozen=True)
class Run:
    """
    ``id`` stays the same when a Run is tried again: record it to not do something twice.
    ``attempt`` is 1 the first time. ``queue`` is set for a queue, ``scheduled_at`` for a schedule.
    """
    id: str
    attempt: int = 1
    queue: Optional[str] = None
    scheduled_at: Optional[datetime] = None


# The platform shim sets it; an instance serves one call at a time.
_run: Optional[dict] = None


def current_run() -> Optional[Run]:
    """The Run that the function works for, None when a request started it."""
    if not _run:
        return None
    at = _run.get("scheduled_at")
    return Run(_run["id"], _run.get("attempt", 1), _run.get("queue") or None,
               datetime.fromisoformat(at.replace("Z", "+00:00")) if at else None)
