"""Build daily player statistics and verified NHL availability."""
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


def availability_context(today):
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
    return playing, injury, report["timestamp"][:10]


def current_club_rosters(teams):
    def club(team):
        try:
            roster = fetch(f"https://api-web.nhle.com/v1/roster/{team}/current")
            return team, [player for group in roster.values() if isinstance(group, list)
                          for player in group if isinstance(player, dict) and isinstance(player.get("id"), int)]
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            return team, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
        rosters = dict(workers.map(club, sorted(teams)))
    missing = sum(players is None for players in rosters.values())
    if missing:
        print(f"Optional NHL club rosters unavailable: {missing}", flush=True)
    return {team: players for team, players in rosters.items() if players is not None}


def league_profiles(rosters, catalogue, playing, injury):
    # A team schedule is attributed only after a current NHL roster confirms
    # the club. Ambiguous membership is omitted while a transaction settles.
    profiles = {}
    ambiguous = set()
    for team, players in rosters.items():
        for player in players:
            pid = str(player["id"])
            if pid not in catalogue:
                continue
            if pid in profiles and profiles[pid]["currentTeam"] != team:
                ambiguous.add(pid)
                continue
            first = player.get("firstName", {}).get("default", "")
            last = player.get("lastName", {}).get("default", "")
            name = f"{first} {last}".strip() if first and last else None
            profiles[pid] = {"currentTeam": team, "tonight": team in playing,
                             "name": name, "injury": injury.get(name_key(name), "") if name else None}
    return {pid: profile for pid, profile in profiles.items() if pid not in ambiguous}


def club_context(rows, catalogue, playing, injury):
    teams = {r["team"] for r in rows if r["team"]}
    if catalogue:
        teams.update(profile["lastBoxscoreTeam"] for profile in catalogue.values())
    rosters = current_club_rosters(teams)
    active = {p["id"] for players in rosters.values() for p in players}
    return active, league_profiles(rosters, catalogue or {}, playing, injury)


def build(pool, source_dir, reconcile=False, recent_rows=None, catalogue=None):
    draft = json.loads((ROOT / "draft.json").read_text())
    end = dt.date.fromisoformat(pool["end"])
    today = dt.datetime.now(ZoneInfo("America/Toronto")).date()
    start = end - dt.timedelta(days=6)
    playing, injury, injury_date = availability_context(today)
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
    result=dict(end=str(end), start=str(start), today=str(today), injuryDate=injury_date, rows=rows)
    if reconcile:
        from absence_history import update
        try:
            active, profiles = club_context(rows, catalogue, playing, injury)
            if catalogue:
                result["leagueProfiles"] = profiles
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




def enrich_official(pool, previous, today=None):
    """Refresh availability for the active roster and retain dated historical evidence."""
    from absence_history import episodes, update
    from official_rosters import available_players, in_roster, roster_players

    today = today or dt.datetime.now(ZoneInfo("America/Toronto")).date()
    playing, injuries, injury_date = availability_context(today)
    board = pool["playerBoard"]
    board.pop("leagueProfiles", None)
    current = [row for row in board["rows"] if row["current"]]
    roster = {(c["name"], p["playerId"]): p for c in pool["contestants"] for p in roster_players(c)}
    logs = available_players(pool["leagueScoring"], {row["id"] for row in board["rows"]})

    def metadata(row):
        ident = row["id"]
        profile = fetch(f"https://api-web.nhle.com/v1/player/{ident}/landing")
        if profile["playerId"] != ident:
            raise ValueError("NHL player metadata ID mismatch")
        name = profile["firstName"]["default"] + " " + profile["lastName"]["default"]
        team = profile.get("currentTeamAbbrev") or row["team"]
        position = profile.get("position") or row["pos"]
        status = next((injuries[name_key(n)] for n in (row["name"], name) if name_key(n) in injuries), "")
        return team, position, status

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
        for row, (team, position, status) in zip(current, workers.map(metadata, current), strict=True):
            row.update(team=team, pos=position, injury=status, tonight=team in playing)
            roster[row["owner"], row["id"]]["team"] = team
    board.update(today=str(today), injuryDate=injury_date)

    # The absence pipeline tracks NHL player identities. Dated ownership is
    # attached to the result afterward, so a trade never duplicates an absence.
    current_ids = {row["id"] for row in current}
    records = previous.get("absenceRecords", [])
    retained = [r for r in records if r["playerId"] in logs and r["playerId"] not in current_ids]
    try:
        active, profiles = club_context(current, pool["leagueScoring"]["catalogue"], playing, injuries)
        board["leagueProfiles"] = profiles
        for row in current:
            row["activeRoster"] = row["id"] in active
        old = {**previous, "rows": [row for row in previous.get("rows", []) if row.get("current", True)]}
        records = retained + update(pool, current, {pid: logs[pid] for pid in current_ids}, fetch, old)
        board["absenceBaselineVersion"] = pool.get("absenceBaselineVersion", previous.get("absenceBaselineVersion"))
    except Exception as error:
        print("Optional official absence update failed:", type(error).__name__)
        records = [r for r in records if r["playerId"] in logs]

    board["absenceRecords"] = sorted(records, key=lambda row: (row["date"], row["gameId"], row["playerId"]))
    by_player = {}
    for record in board["absenceRecords"]:
        by_player.setdefault(record["playerId"], []).append(record)
    for row in board["rows"]:
        player = roster[row["owner"], row["id"]]
        row["absences"] = episodes([r for r in by_player.get(row["id"], ()) if in_roster(player, r["date"])],
                                    {game["gameDate"] for game in logs[row["id"]]})
        if not row["current"]:
            row.update(tonight=None, injury="")
    return pool
