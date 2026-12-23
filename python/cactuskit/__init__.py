"""
The Cactus Library

Licensed under MIT - qerdinger @ 2026
Hosted on GitHub : https://github.com/qerdinger/cactuskit

As a matter of fact, the "cactuize" decorator name comes from an inspiration of @khalidbelk (https://github.com/khalidbelk)
"""

from .cactuskit import (
	ApiMethod,
	ApiProtocol,
	CactusEncoder,
	CactusResponse,
	HttpStatus,
	cactuize,
	cactuize_controller,
	make_res,
)

__all__ = [
	"ApiMethod",
	"ApiProtocol",
	"CactusEncoder",
	"CactusResponse",
	"HttpStatus",
	"cactuize",
	"cactuize_controller",
	"make_res",
]

from .spec import (  # noqa: E402
	Binding,
	Network,
	Optimize,
	Resources,
	cli,
	cron,
	function,
	graphql,
	grpc,
	http,
	kafka,
	queue,
	response,
	scoped,
	webhook,
)

__all__ += [
	"Binding", "Network", "Optimize", "Resources", "cli", "cron", "function",
	"graphql", "grpc", "http", "kafka", "queue", "response", "scoped", "webhook",
]

from .middleware import Parallel, parallel  # noqa: E402
from .web import Request, Response, context  # noqa: E402

__all__ += ["Parallel", "Request", "Response", "context", "parallel"]
