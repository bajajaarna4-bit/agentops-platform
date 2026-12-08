import logging

import structlog
from opentelemetry import trace
from opentelemetry.trace import Tracer


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def get_tracer(name: str = "agentops") -> Tracer:
    return trace.get_tracer(name)


logger = structlog.get_logger("agentops")
