"""Kept for code importing from here: see ``entries`` and ``settings``."""

from .entries import (  # noqa: F401
    Binding, cli, cron, function, graphql, grpc, http, kafka, queue, response, webhook,
)
from .settings import (  # noqa: F401
    NETWORK_MODES, OPTIMIZE_MODES, Network, Optimize, Resources, scoped,
)
