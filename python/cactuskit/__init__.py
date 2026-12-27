"""
The Cactus Library

Licensed under MIT - qerdinger @ 2026
Hosted on GitHub : https://github.com/qerdinger/cactuskit

As a matter of fact, the "cactuize" decorator name comes from an inspiration of @khalidbelk (https://github.com/khalidbelk)
"""

from . import platform as cactus
from . import step
from .declare import ApiMethod, ApiProtocol, cactuize, cactuize_controller
from .entries import (
    Binding,
    cli,
    cron,
    function,
    graphql,
    grpc,
    http,
    kafka,
    queue,
    response,
    webhook,
    websocket,
)
from .middleware import Parallel, parallel
from .platform import CactusError
from .result import CactusEncoder, CactusResponse, HttpStatus, make_res
from .runs import Run, current_run
from .settings import Network, Optimize, Resources, scoped
from .sockets import Socket, SocketEvent
from .step import StepError
from .web import Request, Response, ServerEvent, context, events
from .workflows import Chain, chain

__version__ = "0.6.0"

__all__ = [
    "ApiMethod", "ApiProtocol", "Binding", "CactusEncoder", "CactusError", "CactusResponse", "Chain",
    "HttpStatus", "Network", "Optimize", "Parallel", "Request", "Resources", "Response", "Run", "ServerEvent", "Socket",
    "SocketEvent", "StepError", "cactuize", "cactus",
    "cactuize_controller", "chain", "cli", "context", "cron", "current_run", "events", "function", "graphql", "grpc", "http",
    "kafka", "make_res", "parallel", "queue", "response", "scoped", "step", "webhook", "websocket",
]
