"""Errors raised by the ROInt SDK."""


class RointError(Exception):
    """The API answered with an error: ``status`` (HTTP), ``code`` (e.g. ``not_found``), and ``message``."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
