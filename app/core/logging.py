import logging
import re


class RedactingFilter(logging.Filter):
    """Redacts emails, bearer tokens, and common secret patterns from log records."""

    _PATTERNS = [
        (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
        (re.compile(r"(?i)(bearer|token|secret|password|api_key)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
        (re.compile(r"\b\d{10,13}\b"), "[REDACTED_PHONE]"),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = record.msg
            for pattern, repl in self._PATTERNS:
                msg = pattern.sub(repl, msg)
            record.msg = msg
        return True


def configure_logging() -> None:
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    root.setLevel(logging.INFO)
    redactor = RedactingFilter()
    for h in root.handlers:
        h.addFilter(redactor)
