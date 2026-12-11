import logging
import sys


def setup_logging(level: str = "INFO") -> None:
    """Configure a single, consistent log format for the whole backend."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s", "%H:%M:%S")
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    # Third-party libraries are noisy at INFO level.
    for noisy in ("httpx", "httpcore", "chromadb", "trafilatura", "urllib3", "primp"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
