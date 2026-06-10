"""Scheduling loop. Supports 'daily at RUN_TIME' and fixed-interval modes."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Config
from .runner import run_once

log = logging.getLogger(__name__)


def run_forever(config: Config) -> None:
    if config.schedule_mode == "interval":
        _run_interval(config)
    else:
        _run_daily(config)


def _run_interval(config: Config) -> None:
    log.info("Interval mode: every %d seconds", config.loop_interval_seconds)
    while True:
        _safe_run(config)
        log.info("Sleeping %d seconds until next run", config.loop_interval_seconds)
        time.sleep(config.loop_interval_seconds)


def _run_daily(config: Config) -> None:
    tz = ZoneInfo(config.run_timezone)
    hour, minute = _parse_hhmm(config.run_time)
    log.info("Daily mode: %02d:%02d %s", hour, minute, config.run_timezone)
    while True:
        now = datetime.now(tz)
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        wait = (target - now).total_seconds()
        log.info("Next run at %s (%.0f min away)", target.isoformat(), wait / 60)
        time.sleep(wait)
        _safe_run(config)


def _safe_run(config: Config) -> None:
    try:
        run_once(config)
    except Exception:  # noqa: BLE001 - keep the loop alive across failures
        log.exception("Run failed; will continue with the schedule")


def _parse_hhmm(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    return int(parts[0]), int(parts[1])
