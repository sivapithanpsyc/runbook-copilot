import logging
from contextvars import ContextVar
from opentelemetry import trace


request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Add the current request ID to every application log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.req_id = request_id_var.get()
        ctx = trace.get_current_span().get_span_context()
        record.trace_id = format(ctx.trace_id, "032x") if ctx.is_valid else "-"
        record.span_id = format(ctx.span_id, "016x") if ctx.is_valid else "-"
        return True


def configure_logging() -> logging.Logger:
    """Configure the application's one-line, key=value log format."""

    logger = logging.getLogger("runbookcopilot")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Request start/done events carry the request ID; the built-in access log
    # runs outside the middleware context and would otherwise duplicate them.
    logging.getLogger("uvicorn.access").disabled = True

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(RequestIdFilter())
        handler.setFormatter(
            logging.Formatter(
                                fmt="%(asctime)s %(levelname)s %(message)s req_id=%(req_id)s trace_id=%(trace_id)s span_id=%(span_id)s",
                datefmt="%Y-%m-%dT%H:%M:%S",
            )
        )
        logger.addHandler(handler)

    return logger
