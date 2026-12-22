"""Operational errors must never carry an exception payload or a traceback."""

import logging
import sys


class SafeDiagnostics(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        # Fixed event name and exception class only. Exceptions from the client,
        # storage or transport can contain private request and UI data.
        return f"{msg} ({type(sys.exception()).__name__})", {"exc_info": False}


def for_module(name):
    return SafeDiagnostics(logging.getLogger(name), {})
