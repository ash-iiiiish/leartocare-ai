"""Logging setup.

Rule for the whole code base: never log message text, session tokens or API keys.
Log events, ids, statuses and error types only.
"""

import logging


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
