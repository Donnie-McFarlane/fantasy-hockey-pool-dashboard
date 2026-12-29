"""Update absence history independently of scoring; preserve all scoring fields."""
import concurrent.futures
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo
from player_board import fetch
from absence_history import update

def main(path):
    pool=json.loads(path.read_text())
    board=pool["playerBoard"]
    rows=[row for row in board["rows"] if row.get("current",True)]
    ids={p["playerId"] for c in pool["contestants"] for p in c["players"]}
    if {r["id"] for r in rows}!=ids: raise ValueError("Roster mismatch")
    def log(pid):
        return pid,fetch(f"https://api-web.nhle.com/v1/player/{pid}/game-log/20262027/2")["gameLog"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        logs=dict(ex.map(log,sorted(ids)))
    # Absence cutoff is independent of the scoring checkpoint date.
    cutoff=str(dt.datetime.now(ZoneInfo("America/Toronto")).date()-dt.timedelta(days=1))
    context=dict(pool,end=cutoff)
    previous=dict(board)
    records=update(context,rows,logs,fetch,previous)
    retained=[record for record in board.get("absenceRecords",[]) if record["playerId"] not in ids]
    board["absenceRecords"]=sorted(records+retained,key=lambda row:(row["date"],row["gameId"],row["playerId"]))
    board["absenceBaselineVersion"]=context.get("absenceBaselineVersion",previous.get("absenceBaselineVersion"))
    board["absenceThrough"]=cutoff
    if board["absenceBaselineVersion"]!=2: raise RuntimeError("Historical absence backfill incomplete")
    staging=path.with_suffix(".absence-next")
    staging.write_text(json.dumps(pool,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    staging.replace(path)
    print(f"Absence backfill complete: {len(records)} records through {cutoff}",flush=True)

if __name__=="__main__": main(Path(sys.argv[1]))
