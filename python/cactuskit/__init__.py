"""
The Cactus Library

Licensed under MIT - qerdinger @ 2026
Hosted on GitHub : https://github.com/qerdinger/cactuskit

As a matter of fact, the "cactuize" decorator name comes from an inspiration of @khalidbelk (https://github.com/khalidbelk)
"""

from . import platform as cactus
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
)
from .middleware import Parallel, parallel
from .platform import CactusError
from .result import CactusEncoder, CactusResponse, HttpStatus, make_res
from .settings import Network, Optimize, Resources, scoped
from .web import Request, Response, context

__version__ = "0.4.0"

__all__ = [
    "ApiMethod", "ApiProtocol", "Binding", "CactusEncoder", "CactusError", "CactusResponse", "HttpStatus",
    "Network", "Optimize", "Parallel", "Request", "Resources", "Response", "cactuize", "cactus",
    "cactuize_controller", "cli", "context", "cron", "function", "graphql", "grpc", "http",
    "kafka", "make_res", "parallel", "queue", "response", "scoped", "webhook",
]
