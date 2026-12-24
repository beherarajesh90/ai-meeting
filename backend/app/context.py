"""Per-request context. The middleware sets the id, and the error handler and logs read it."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
