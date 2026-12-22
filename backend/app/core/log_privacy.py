"""Keep personal data out of the production logs.

Nothing deletes container logs by age, so the privacy policy relies on them not holding this in the first place.
"""
import logging
import re

_RULES = [
    (re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    # Query strings carry coordinates, one-time links and API keys
    (re.compile(r"\?[^\s\"'<>]+"), "?[removed]"),
    (re.compile(r"(/vehicles/lookup/)[^\s\"']+"), r"\1[registration]"),
    # slowapi names the visitor it blocked
    (re.compile(r"(ratelimit [^(]*\()[^)]*\)"), r"\1[visitor])"),
    # OSRM takes the starting point in the path
    (re.compile(r"(/table/v1/driving/)[^\s\"']+"), r"\1[coordinates]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    """Redacts the finished line, so tracebacks and other libraries' messages are covered too."""

    def __init__(self, inner: logging.Formatter) -> None:
        super().__init__()
        self._inner = inner

    def format(self, record: logging.LogRecord) -> str:
        return redact(self._inner.format(record))


def install_log_redaction() -> None:
    # uvicorn's loggers have their own handlers and don't pass records up to the root logger
    for name in (None, "uvicorn", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            if not isinstance(handler.formatter, RedactingFormatter):
                handler.setFormatter(RedactingFormatter(handler.formatter or logging.Formatter()))
