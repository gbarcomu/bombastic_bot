"""Entry point.

    python -m bombastic_bot          # run on the configured schedule
    python -m bombastic_bot --once   # run a single cycle and exit (cron / testing)
"""

from __future__ import annotations

import argparse
import logging

from .config import Config
from .runner import run_once
from .scheduler import run_forever


def main() -> None:
    parser = argparse.ArgumentParser(prog="bombastic_bot", description="Bombastic meme trading bot")
    parser.add_argument("--once", action="store_true", help="run a single cycle then exit")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    config = Config.from_env()
    config.validate()

    if args.once:
        run_once(config)
    else:
        run_forever(config)


if __name__ == "__main__":
    main()
