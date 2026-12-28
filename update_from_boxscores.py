"""Fallback: use official NHL final game box scores for the next day.

Calls the existing append_day validation and score aggregation, substituting
official box-score skater records for the unavailable NHL stats REST endpoint.
"""

import datetime as dt
import json

import update_pool_day as updater


def boxscore_rows(date, drafted_ids):
    return updater.boxscore_rows(date, set(drafted_ids))


if __name__ == "__main__":
    pool = json.loads(updater.DATA_PATH.read_text(encoding="utf-8"))
    date = dt.date.fromisoformat(pool["end"]) + dt.timedelta(days=1)
    yesterday = dt.datetime.now(updater.ZoneInfo("America/Toronto")).date() - dt.timedelta(days=1)
    if date != yesterday:
        raise SystemExit(f"Expected exactly yesterday: next day={date}, yesterday={yesterday}")
    updater.player_game_rows = boxscore_rows
    updater.main()
