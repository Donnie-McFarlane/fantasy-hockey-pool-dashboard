"""Build daily player statistics for the fixed DonniesPool rosters."""
import concurrent.futures
import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import statistics
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent


def fetch(url):
    result = subprocess.run(["curl", "-fsSL", "--retry", "2", "--connect-timeout", "8", "--max-time", "30", url],
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def name_key(name):
    return re.sub("[^a-z]", "", unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode())


def build(pool, source_dir, reconcile=False, recent_rows=None):
    draft = json.loads((ROOT / "draft.json").read_text())
    end = dt.date.fromisoformat(pool["end"])
    today = dt.datetime.now(ZoneInfo("America/Toronto")).date()
    start = end - dt.timedelta(days=6)
    schedule = fetch(f"https://api-web.nhle.com/v1/score/{today}")
    assert schedule["currentDate"] == str(today)
    playing = {game[side]["abbrev"] for game in schedule["games"] if game["gameType"] == 2
               and game.get("gameScheduleState") not in ("PPD", "CNCL") for side in ("homeTeam", "awayTeam")}
    report = fetch("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/injuries")
    if not report["injuries"] or not report["timestamp"]:
        raise ValueError("Empty NHL injury report")
    injury = {}
    for club in report["injuries"]:
        for item in club["injuries"]:
            if item.get("status") and item["status"].lower() not in ("active","healthy"):
                injury[name_key(item["athlete"]["displayName"])] = item["status"]
    players = [p for c in pool["contestants"] for p in c["players"]]
    # Read the same validated scoring lines as the standings, including zero-point appearances.
    dates = [start + dt.timedelta(days=i) for i in range(7)]
    if recent_rows is not None:
        day_rows = [recent_rows[day.isoformat()] for day in dates]
    else:
        import importlib.util
        spec = importlib.util.spec_from_file_location("donniespool_scores", source_dir / "update_pool_day.py")
        scoring = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scoring)
        player_ids = {p["playerId"] for p in players}

        def scored_day(day):
            return scoring.boxscore_rows(day, player_ids)

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            day_rows = list(executor.map(scored_day, dates))
    night = {}
    week = {}
    for day, records in zip(dates, day_rows):
        seen = set()
        for row in records:
            key = (row["playerId"], row["gameId"])
            if key in seen:
                raise ValueError(f"Duplicate player game on {day}: {key}")
            seen.add(key)
            ident = row["playerId"]
            week[ident] = week.get(ident, 0) + row["points"]
            if day == end:
                night[ident] = night.get(ident, 0) + row["points"]

    season_logs = {}
    if reconcile:
        history = {r["date"]:r for r in pool["history"]}
        # Full season player logs are retrieved once per roster player. They
        # supply the pre-window baseline without trusting stale player totals.
        def season_log(p):
            ident=p["playerId"]
            data=fetch(f"https://api-web.nhle.com/v1/player/{ident}/game-log/20262027/2")
            games=data["gameLog"]
            season_logs[ident]=games
            keys=[g["gameId"] for g in games]
            if len(keys)!=len(set(keys)): raise ValueError("Duplicate game log")
            return ident, sum(int(g["points"]) for g in games if g["gameDate"]<str(start))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            baseline=dict(executor.map(season_log,players))
        for c in pool["contestants"]:
            name=c["name"]
            running=sum(baseline[p["playerId"]] for p in c["players"])
            prior=history[str(start-dt.timedelta(days=1))][name]
            if running!=prior:
                raise ValueError(f"{name}: correction predates rolling window; full historical rebuild required")
            for day,records in zip(dates,day_rows):
                gained=sum(r["points"] for r in records if r["playerId"] in {p["playerId"] for p in c["players"]})
                running+=gained
                old=history[str(day)][name]
                if old!=running: print(f"Scoring reconciliation {day}: {name} {old} -> {running}",flush=True)
                history[str(day)][name]=running
                for update in pool.get("updates",[]):
                    if update["date"]==str(day): update["dailyContestantPoints"][name]=gained
            c["actualPoints"]=running
            for p in c["players"]:
                ident=p["playerId"]
                p["nhlPoints"]=baseline[ident]+week.get(ident,0)
                p["difference"]=p["nhlPoints"]-p["pdfPoints"]
            if sum(p["nhlPoints"] for p in c["players"])!=running: raise ValueError("Reconciliation failed")
        pool["medianPoints"]=statistics.median(c["actualPoints"] for c in pool["contestants"])
        pool["observedMedianPointsPerDay"]=pool["medianPoints"]/pool["days"]

    def player_row(p):
        ident = str(p["playerId"])
        round_no, position, team = draft[ident]
        profile = fetch(f"https://api-web.nhle.com/v1/player/{ident}/landing")
        assert profile["playerId"] == p["playerId"]
        team = profile.get("currentTeamAbbrev") or team
        names = [p["name"],p["nhlName"],profile["firstName"]["default"]+" "+profile["lastName"]["default"]]
        status = next((injury[name_key(n)] for n in names if name_key(n) in injury), "")
        return dict(id=p["playerId"], name=p["name"], owner=p["contestant"], team=team, pos=profile.get("position") or position,
                    round=round_no, total=p["nhlPoints"], night=night.get(p["playerId"]), playedLastNight=p["playerId"] in night,
                    week=week.get(p["playerId"]), injury=status, tonight=team in playing)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        rows = list(executor.map(player_row, players))
    history = {r["date"]:r for r in pool["history"]}
    for c in pool["contestants"]:
        name = c["name"]
        group = [r for r in rows if r["owner"] == name]
        assert sorted(r["round"] for r in group) == list(range(1,13))
        for key,days in (("night",1),("week",7)):
            base = history.get(str(end-dt.timedelta(days=days)),{}).get(name,0)
            if sum((r[key] or 0) for r in group) != c["actualPoints"]-base:
                raise ValueError(f"{name}: {key} player totals disagree with standings")
    previous=pool.get("playerBoard",{})
    result=dict(end=str(end), start=str(start), today=str(today), injuryDate=report["timestamp"][:10], rows=rows)
    if reconcile:
        from absence_history import update
        try:
            active=set()
            for team in sorted({r["team"] for r in rows}):
                try:
                    roster=fetch(f"https://api-web.nhle.com/v1/roster/{team}/current")
                    active.update(p["id"] for group in roster.values() if isinstance(group,list) for p in group if "id" in p)
                except Exception as exc:
                    print("Optional roster unavailable:",team,type(exc).__name__)
            for r in rows: r["activeRoster"]=r["id"] in active
            result["absenceRecords"]=update(pool,rows,season_logs,fetch,previous)
            result["absenceBaselineVersion"]=pool.get("absenceBaselineVersion",previous.get("absenceBaselineVersion"))
        except Exception as exc:
            print("Optional absence update failed:",type(exc).__name__)
            result["absenceRecords"]=previous.get("absenceRecords",[])
            result["absenceBaselineVersion"]=previous.get("absenceBaselineVersion")
            old={r["id"]:r for r in previous.get("rows",[])}
            for r in rows: r["absences"]=old.get(r["id"],{}).get("absences",[])
    return result


