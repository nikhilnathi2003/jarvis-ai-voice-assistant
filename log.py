"""Tiny shared logger: everything MAHORAGA does is written to mahoraga.log
(next to the code), so you can always open it and see what happened.
"""
import logging
import os
from logging.handlers import RotatingFileHandler

_LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mahoraga.log")
_configured = False


def get_logger(name: str) -> logging.Logger:
    global _configured
    if not _configured:
        handler = RotatingFileHandler(_LOG_PATH, maxBytes=1_000_000, backupCount=2,
                                      encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s  %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S"))
        root = logging.getLogger("mahoraga")
        root.setLevel(logging.INFO)
        root.addHandler(handler)
        _configured = True
    return logging.getLogger(f"mahoraga.{name}")
