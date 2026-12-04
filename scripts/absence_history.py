"""Retrospective, pool-only availability records. Never infer a specific cause."""
import datetime as dt
import re
import json
from pathlib import Path
import subprocess
import unicodedata
from html.parser import HTMLParser
from collections import defaultdict

def episodes(records, played):
    result=[]
    for r in sorted(records, key=lambda x:(x["date"],x["gameId"])):
        key=(r["code"],r.get("reason",""))
        prior=result[-1] if result else None
        gap=sum(prior["lastDate"]<d<r["date"] for d in played) if prior else 0
        if prior and prior["_key"]==key and gap<=2:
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

class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines=[]
        self.current=None
    def handle_starttag(self, tag, attrs):
        if tag=="p": self.current=[]
    def handle_data(self, data):
        if self.current is not None: self.current.append(data)
    def handle_endtag(self, tag):
        if tag=="p" and self.current is not None:
            self.lines.append("".join(self.current).strip())
            self.current=None

def normalize(text):
    return unicodedata.normalize("NFKD",text).encode("ascii","ignore").decode().lower()

def parse_report(lines, rows):
    found={}
    for line in lines:
        m=re.match(r"^(Scratched|Injured|Suspended)\s*:\s*(.*)",line,re.I)
        if not m: continue
        category,body=m.groups()
        body=normalize(body)
        for row in rows:
            name=normalize(row["name"])
            match=re.search(r"(?<![\w])"+re.escape(name)+r"(?![\w])(?:\s*\(([^)]*)\))?",body)
            if not match: continue
            reason=(match.group(1) or "").strip()
            icon,code=designation(reason)
            if code=="UNK":
                icon,code={"scratched":("🪑","SCR"),"injured":("🩼","INJ"),"suspended":("🪑","SUSP")}[category.lower()]
            value=(icon,code,reason or code)
            if row["id"] in found and found[row["id"]]!=value: found[row["id"]]=None
            else: found[row["id"]]=value
    return {k:v for k,v in found.items() if v is not None}

def current_report(end, rows):
    url="https://www.nhl.com/news/nhl-lineup-projections-2026-27-season"
    raw=subprocess.run(["curl","-fsSL","--max-time","15",url],check=True,capture_output=True,text=True).stdout
    # Rolling article must explicitly identify the requested publication date.
    date=dt.date.fromisoformat(end)
    if not re.search(r'"datePublished"\s*:\s*"'+re.escape(end),raw) and not re.search(r'"dateModified"\s*:\s*"'+re.escape(end),raw):
        return {}
    parser=Paragraphs()
    parser.feed(raw)
    return parse_report(parser.lines,rows)

def load_ledger():
    data=json.loads((Path(__file__).resolve().parents[1]/"data"/"roster_transactions.json").read_text())
    if data["schemaVersion"]!=1: raise ValueError("Unsupported roster ledger")
    for pid, intervals in data["players"].items():
        if not pid.isdigit(): raise ValueError("Invalid player ID")
        last=None
        for entry in intervals:
            start=dt.date.fromisoformat(entry["from"])
            end=dt.date.fromisoformat(entry["through"])
            if start>end or (last is not None and start<=last): raise ValueError("Overlapping or invalid eligibility intervals")
            if type(entry["eligible"]) is not bool or not entry["source"] or not re.fullmatch(r"[A-Z]{3}",entry["team"]): raise ValueError("Invalid eligibility evidence")
            last=end
    return data["players"]

def verified_state(ledger,pid,day):
    return next((e for e in ledger.get(str(pid),[]) if e["from"]<=day<=e["through"]),None)

def eligible_team(ledger,pid,day,team,row,old,previous,end,reported):
    verified=verified_state(ledger,pid,day)
    if verified is not None:
        return verified["eligible"] and verified["team"]==team
    # A dated report can corroborate an injured player outside the active roster,
    # but never overrides a verified transaction or a conflicting team snapshot.
    adjacent=day==end and previous.get("end")==str(dt.date.fromisoformat(day)-dt.timedelta(days=1))
    same=old.get(pid,{}).get("team")==team==row["team"]
    active=old.get(pid,{}).get("activeRoster") is True and row.get("activeRoster") is True
    return adjacent and same and (active or (pid in reported and reported[pid][0]=="🩼"))

def update(pool, rows, logs, fetch, previous):
    end=pool["end"]
    ledger=load_ledger()
    exceptions=[]
    old={r["id"]:r for r in previous.get("rows",[])}
    records={ (r["playerId"],r["gameId"]):dict(r) for r in previous.get("absenceRecords",[]) if r["playerId"] in logs}
    for key,record in list(records.items()):
        state=verified_state(ledger,record["playerId"],record["date"])
        if state is not None and (not state["eligible"] or state["team"]!=record["team"]): del records[key]
    # Revisit recent dates; historical team assignment requires corroboration.
    start=dt.date.fromisoformat(pool["start"])
    finish=dt.date.fromisoformat(end)
    backfill=previous.get("absenceBaselineVersion")!=2
    days=[str(finish-dt.timedelta(days=i)) for i in range((finish-start).days+1 if backfill else 7) if finish-dt.timedelta(days=i)>=start]
    failed=False
    by_id={r["id"]:r for r in rows}
    try: reported=current_report(end,rows)
    except Exception as exc:
        print("Optional NHL lineup report unavailable:",type(exc).__name__)
        reported={}
    # NHL publishes permanent, dated individual game previews.
    clubs=dict(zip("ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split(), "anaheim-ducks,boston-bruins,buffalo-sabres,carolina-hurricanes,columbus-blue-jackets,calgary-flames,chicago-blackhawks,colorado-avalanche,dallas-stars,detroit-red-wings,edmonton-oilers,florida-panthers,los-angeles-kings,minnesota-wild,montreal-canadiens,new-jersey-devils,nashville-predators,new-york-islanders,new-york-rangers,ottawa-senators,philadelphia-flyers,pittsburgh-penguins,seattle-kraken,san-jose-sharks,st-louis-blues,tampa-bay-lightning,toronto-maple-leafs,utah-mammoth,vancouver-canucks,vegas-golden-knights,winnipeg-jets,washington-capitals".split(",")))
    def preview(g, day):
        date=dt.date.fromisoformat(day)
        slug=date.strftime("%B").lower()+"-"+str(date.day)+"-"+str(date.year)
        url="https://www.nhl.com/news/"+clubs[g["awayTeam"]["abbrev"]]+"-"+clubs[g["homeTeam"]["abbrev"]]+"-game-preview-"+slug
        raw=subprocess.run(["curl","-fsSL","--max-time","8",url],check=True,capture_output=True,text=True).stdout
        parser=Paragraphs()
        parser.feed(raw)
        return parse_report(parser.lines,rows),url
    for day in sorted(days):
        try:
            games=fetch("https://api-web.nhle.com/v1/score/"+day)["games"]
        except Exception as exc:
            failed=True
            print("Optional absence schedule unavailable:",day,type(exc).__name__)
            continue
        for g in games:
            if g.get("gameType")!=2 or g.get("gameState") not in ("FINAL","OFF"): continue
            gid=g["id"]
            # Skip games with no eligible drafted nonparticipant.
            teams={g[side]["abbrev"] for side in ("homeTeam","awayTeam")}
            if not any(not any(a["gameId"]==gid for a in logs[pid]) and (row["team"] in teams or any(eligible_team(ledger,pid,day,t,row,old,previous,end,reported) for t in teams)) for pid,row in by_id.items()):
                continue
            try:
                box=fetch(f"https://api-web.nhle.com/v1/gamecenter/{gid}/boxscore")
                sides=box["playerByGameStats"]
            except Exception as exc:
                failed=True
                print("Optional absence boxscore unavailable:",gid,type(exc).__name__)
                continue
            game_report={}
            game_source=""
            if any((pid,gid) in records and records[pid,gid]["code"]=="UNK" for pid in by_id) or day==end:
                try: game_report,game_source=preview(g,day)
                except Exception: pass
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
                    recent=eligible_team(ledger,pid,day,team,row,old,previous,end,reported)
                    state=verified_state(ledger,pid,day)
                    if state is not None and not recent: continue
                    if not recent and key not in records:
                        if day==end and team==row["team"]:
                            exceptions.append(dict(playerId=pid,date=day,team=team,gameId=gid,reason="Eligibility not established"))
                        continue
                    if key in records and records[key]["team"]!=team: continue
                    icon,code="🪑","UNK"
                    if day==end and recent and row.get("injury") and old.get(pid,{}).get("injury")==row["injury"]:
                        icon,code=designation(row["injury"])
                    reason=code
                    source="ESPN adjacent snapshots" if code!="UNK" else "NHL boxscore"
                    if day==end and pid in reported:
                        ri,rc,reason=reported[pid]
                        if code=="UNK" or ri!=icon or rc not in ("INJ","SCR"):
                            icon,code=ri,rc
                        source="NHL lineup report"
                    if pid in game_report:
                        icon,code,reason=game_report[pid]
                        source=game_source
                    if key not in records or (records[key]["code"]=="UNK" and code!="UNK"):
                        records[key]=dict(playerId=pid,gameId=gid,date=day,team=team,icon=icon,code=code,reason=reason,source=source)
    for row in rows:
        pid=row["id"]
        if old.get(pid) and (old[pid].get("team")!=row["team"] or old[pid].get("activeRoster")!=row.get("activeRoster")):
            exceptions.append(dict(playerId=pid,date=end,team=row["team"],reason="Team or active roster changed"))
        row["eligibilityReview"]=[e for e in exceptions if e["playerId"]==pid]
        row["absences"]=episodes([r for r in records.values() if r["playerId"]==pid],{a["gameDate"] for a in logs[pid]})
    if not failed: pool["absenceBaselineVersion"]=2
    print("Roster eligibility review:",json.dumps(exceptions,separators=(",",":")),flush=True)
    return sorted(records.values(),key=lambda r:(r["date"],r["gameId"],r["playerId"]))
