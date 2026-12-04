"""Retrospective, pool-only availability records. Never infer a specific cause."""
import datetime as dt
import re
from collections import defaultdict

def episodes(records, played):
    result=[]
    for r in sorted(records, key=lambda x:(x["date"],x["gameId"])):
        key=(r["code"],r.get("reason",""))
        prior=result[-1] if result else None
        gap=sum(prior["lastDate"]<d<r["date"] for d in played) if prior else 0
        if prior and prior["_key"]==key and key[0]!="UNK" and gap<=2:
            prior["games"]+=1
            prior["lastDate"]=r["date"]
        else:
            result.append(dict(initialDate=r["date"],lastDate=r["date"],games=1,code=r["code"],reason=r.get("reason",""),icon=r["icon"],_key=key))
    for r in result: del r["_key"]
    return result

def designation(status):
    key=re.sub(r"[^a-z0-9]","",str(status or "").lower())
    codes={"daytoday":"DTD","dtd":"DTD","injuredreserve":"IR","ir":"IR","longterminjuredreserve":"LTIR","ltir":"LTIR","irnonroster":"IR-NR","injuredreservenonroster":"IR-NR","out":"OUT","illness":"ILL","suspended":"SUSP","suspension":"SUSP","healthyscratch":"HS","scratched":"SCR","rest":"REST","restday":"REST","personalreasons":"PERS","personalabsence":"PERS","leaveofabsence":"LOA"}
    code=codes.get(key,"UNK")
    return ("🩼" if code in {"DTD","IR","LTIR","IR-NR","OUT","ILL"} else "🪑",code)

def update(pool, rows, logs, fetch, previous):
    end=pool["end"]
    old={r["id"]:r for r in previous.get("rows",[])}
    records={ (r["playerId"],r["gameId"]):dict(r) for r in previous.get("absenceRecords",[]) if r["playerId"] in logs}
    # Revisit recent dates; historical team assignment requires corroboration.
    days=[str(dt.date.fromisoformat(end)-dt.timedelta(days=i)) for i in range(7)]
    by_id={r["id"]:r for r in rows}
    for day in sorted(days):
        try:
            games=fetch("https://api-web.nhle.com/v1/score/"+day)["games"]
        except Exception as exc:
            print("Optional absence schedule unavailable:",day,type(exc).__name__)
            continue
        for g in games:
            if g.get("gameType")!=2 or g.get("gameState") not in ("FINAL","OFF"): continue
            gid=g["id"]
            try:
                box=fetch(f"https://api-web.nhle.com/v1/gamecenter/{gid}/boxscore")
                sides=box["playerByGameStats"]
            except Exception as exc:
                print("Optional absence boxscore unavailable:",gid,type(exc).__name__)
                continue
            for side in ("homeTeam","awayTeam"):
                team=g[side]["abbrev"]
                if side not in sides: continue
                dressed={p["playerId"] for group in sides[side].values() if isinstance(group,list) for p in group if "playerId" in p}
                if not dressed: continue
                for pid,row in by_id.items():
                    key=(pid,gid)
                    appearances=logs[pid]
                    if pid in dressed or any(a["gameId"]==gid for a in appearances):
                        records.pop(key,None)
                        continue
                    before=[a for a in appearances if a["gameDate"]<day]
                    after=[a for a in appearances if a["gameDate"]>day]
                    prior=max(before,key=lambda a:a["gameDate"],default={})
                    following=min(after,key=lambda a:a["gameDate"],default={})
                    # Require bracketing appearances or a dated previous/current team snapshot.
                    bracket=prior.get("teamAbbrev")==team==following.get("teamAbbrev")
                    recent=day==end and previous.get("end")==str(dt.date.fromisoformat(day)-dt.timedelta(days=1)) and old.get(pid,{}).get("team")==team==row["team"] and row.get("activeRoster",False)
                    if not (bracket or recent or key in records): continue
                    if key in records and records[key]["team"]!=team: continue
                    icon,code="🪑","UNK"
                    if recent and row.get("injury") and old.get(pid,{}).get("injury")==row["injury"]:
                        icon,code=designation(row["injury"])
                    if key not in records or (records[key]["code"]=="UNK" and code!="UNK"):
                        records[key]=dict(playerId=pid,gameId=gid,date=day,team=team,icon=icon,code=code,reason=code,source="ESPN adjacent snapshots" if code!="UNK" else "NHL boxscore")
    for row in rows:
        pid=row["id"]
        row["absences"]=episodes([r for r in records.values() if r["playerId"]==pid],{a["gameDate"] for a in logs[pid]})
    return sorted(records.values(),key=lambda r:(r["date"],r["gameId"],r["playerId"]))
