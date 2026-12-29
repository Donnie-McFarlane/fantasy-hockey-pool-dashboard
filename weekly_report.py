"""Generate and optionally email the Bat's Pool Sunday report.

Reads the validated, decrypted live checkpoint. NHL player game logs provide
per-player game counts, daily points, and draft-round weekly scores.
"""

import argparse
import concurrent.futures
import datetime as dt
import html
import imaplib
from collections import defaultdict
import json
import os
import re
import smtplib
import ssl
import subprocess
import time
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.official_rosters import available_players, current_players, in_roster, roster_players

from scripts.player_board import fetch
from render_chart import POOL_URL, live_names, relabel

TZ = ZoneInfo("America/Toronto")
SENDER = os.environ.get("WEEKLY_SENDER", "")
RECIPIENTS = tuple(os.environ.get("WEEKLY_RECIPIENTS", "").replace(",", " ").split())
DASHBOARD = "https://batspool2027-private.pages.dev/"
SEASON = "20262027"
BODY_SIZE = 15
HEADER_BG = "#dce6ee"
ROW_BORDER = "#e4e9ed"
TABLE_WIDTHS = {"standings": (7,29,13,12,11,14,14), "picks": (51,12,13,24), "matchup": (36,15,19,30)}

def note(s):
    return '<p style="font-size:13px;color:#587084;margin:6px 0 14px;line-height:1.4">'+stat_text(s)+"</p>"



SUBJECTS = {2: "The SMT Report", 4: "The Friday Check-Up", 6: "The Sunday Review"}
DAY = dt.timedelta(days=1)
API = "https://api-web.nhle.com/v1/"

def dates(first, last):
    return [first + i*DAY for i in range(max(0,(last-first).days+1))]

def windows(day):
    if day.weekday() not in SUBJECTS:
        raise ValueError("Report date must be Wednesday, Friday or Sunday")
    return day-(3 if day.weekday()==2 else 2)*DAY, day-DAY, day+(2 if day.weekday()==6 else 1)*DAY

def game_log(player):
    ident = player["playerId"]
    games = fetch(API+f"player/{ident}/game-log/{SEASON}/2")["gameLog"]
    if not isinstance(games,list):
        raise ValueError("Invalid player game log")
    return ident,games

def score_day(day):
    data=fetch(API+f"score/{day}")
    if data["currentDate"]!=str(day):
        raise ValueError("Wrong score date")
    return [g for g in data["games"] if g["gameType"]==2 and g.get("gameScheduleState") not in ("PPD","CNCL")]

def ranks(values):
    return {n:1+sum(v>x for v in values.values()) for n,x in values.items()}

def player_key(p):
    parts=p["name"].casefold().split()
    return (-p["points"],-p["goals"],p["season"],parts[-1],p["name"].casefold())

def top_picks(players):
    """Select point tiers, retaining the existing deterministic tie breakers.

    Never include zero-point players or a tier below half the leader's points.
    A tier is all players with the same point total. At most five appear.
    """
    ordered = sorted((p for p in players if p["points"] > 0), key=player_key)
    if not ordered:
        return []
    leader = ordered[0]["points"]
    tiers = []
    for p in ordered:
        if 2 * p["points"] < leader:
            break
        if not tiers or tiers[-1][0]["points"] != p["points"]:
            tiers.append([])
        tiers[-1].append(p)
    top = tiers[0]
    if len(top) >= 3:
        return top[:5]
    if len(tiers) == 1:
        return top
    second = tiers[1]
    if len(top) == 1 and len(second) >= 2:
        return (top + second)[:5]
    selected = (top + second)[:5]
    if len(tiers) >= 3 and len(selected) == len(top) + len(second):
        third = tiers[2]
        if len(third) <= 3 and len(selected) + len(third) <= 5:
            selected += third
    return selected[:5]

def summarize(pool, logs, first, last, draft, diagnostic=False):
    names=[c["name"] for c in pool["contestants"]]
    history={x["date"]:x for x in pool["history"]}
    before={n:history.get(str(first-DAY),{}).get(n,0) for n in names}
    after={n:history[str(last)][n] for n in names}
    delta={n:after[n]-before[n] for n in names}
    rb,ra=ranks(before),ranks(after)
    moves={n:rb[n]-ra[n] for n in names}
    players=[]; pd=[]; cd=defaultdict(int)
    for c in pool["contestants"]:
        for p in roster_players(c):
            ident=p["playerId"]; games=logs[ident]
            eligible=[g for g in games if str(first)<=g["gameDate"]<=str(last) and in_roster(p,g["gameDate"])]
            daily=defaultdict(int)
            for g in eligible:
                daily[g["gameDate"]]+=int(g["points"])
            for d,pts in daily.items():
                pd.append((pts,p["name"],c["name"],d))
                cd[c["name"],d]+=pts
            round_no,_,team=draft.get(str(ident),(None,None,p.get("team","")))
            round_no=p.get("draftRound",round_no)
            prior=[g for g in games if g["gameDate"]<=str(last) and in_roster(p,g["gameDate"])]
            latest=max(prior,key=lambda g:g["gameDate"],default={})
            players.append(dict(name=p["name"],owner=c["name"],round=round_no,team=latest.get("teamAbbrev",team),
                                points=sum(daily.values()),goals=sum(int(g["goals"]) for g in eligible),
                                season=sum(int(g["points"]) for g in prior)))
    discrepancies=[]
    for n in names:
        actual=sum(p["points"] for p in players if p["owner"]==n)
        if delta[n]!=actual:
            if not diagnostic: raise ValueError("Player totals disagree with checkpoint")
            discrepancies.append([n,str(first)+" to "+str(last),delta[n],actual,actual-delta[n]])
            for d in dates(first,last):
                saved=history[str(d)][n]-history.get(str(d-DAY),{}).get(n,0)
                observed=cd[n,str(d)]
                if saved!=observed: discrepancies.append([n,str(d),saved,observed,observed-saved])
    ordered=sorted(names,key=lambda n:(-delta[n],n.casefold()))
    rounds=[min((p for p in players if p["round"]==i),key=player_key,default=None) for i in range(1,13)]
    elapsed=(first-DAY-dt.date.fromisoformat(pool["history"][0]["date"])).days+1
    duration=(last-first).days+1
    pace={n:after[n]/(elapsed+duration)-before[n]/elapsed for n in names} if elapsed>0 else {}
    return locals()

def h(v): return html.escape(str(v))
def stat_text(value):
    """Escape text and keep compact statistics intact without binding names."""
    pattern = r"\([^()\n]{1,24}\)\**|(?<![\w])\d+(?:[-–]\d+)+\**(?!\w)|(?<![\w])\d+\*+|(?<!\w)[+-]\d+(?!\w)|(?<!\w)\d+ (?:pts|points|goals)(?!\w)"
    value = str(value)
    chunks = []
    end = 0
    for m in re.finditer(pattern, value):
        chunks.append(h(value[end:m.start()]))
        chunks.append('<span style="white-space:nowrap">'+h(m.group()).replace(" ", "&nbsp;")+'</span>')
        end = m.end()
    chunks.append(h(value[end:]))
    return "".join(chunks)

def para(s): return '<p style="margin:0 0 18px;line-height:22px;mso-line-height-rule:exactly">'+stat_text(s)+"</p>"
def section(s):
    return ('<h2 style="font-family:Arial,Helvetica,sans-serif;font-size:18px;'
            'line-height:1.3;font-weight:700;text-align:center;color:#173b55;'
            'border-top:1px solid #d8e2e9;padding:12px 0 6px;'
            'margin:22px 0 12px">' + h(s) + '</h2>')

def subheading(s):
    return ('<h3 style="font-family:Arial,Helvetica,sans-serif;font-size:15px;'
            'font-weight:700;line-height:1.4;text-align:center;color:#274b64;'
            'margin:16px 0 7px">' + h(s) + '</h3>')

def field(label,value): return subheading(label)+para(value)

class Markup(str):
    """Trusted, internally generated HTML for a table cell."""

def logo(team, size=15):
    if not isinstance(team, str) or not re.fullmatch(r"[A-Z]{2,4}", team):
        return ""
    url = f"cid:{team}_trimmed.png"
    return (f'<img src="{url}" alt="{h(team)} logo" width="{size}" height="{size}" align="absmiddle" '
            'style="display:inline-block;vertical-align:middle;margin-left:0;border:0;line-height:0" />')

def trailing_logo(name, team):
    label=h(name)
    image=logo(team)
    if not image: return label
    prefix, sep, last=label.rpartition(" ")
    return (prefix+sep if sep else "")+'<span style="white-space:nowrap">'+last+"&nbsp;"+image+'</span>'

def player_label(name, team):
    return Markup(trailing_logo(name, team))

def ordinal(value):
    if not isinstance(value, int) or not 1 <= value <= 32:
        return "N/A"
    suffix = "th" if 11 <= value % 100 <= 13 else {1:"st",2:"nd",3:"rd"}.get(value % 10, "th")
    return str(value) + suffix

def gradient(value, minimum, maximum, colors):
    """Interpolate RGB colours; equal-valued ranges remain neutral white."""
    if maximum <= minimum:
        return "#ffffff"
    fraction = min(1.0, max(0.0, (value - minimum) / (maximum - minimum)))
    segment = min(len(colors)-2, int(fraction * (len(colors)-1)))
    weight = fraction * (len(colors)-1) - segment
    a, b = colors[segment], colors[segment + 1]
    rgb = tuple(round(a[i] * (1 - weight) + b[i] * weight) for i in range(3))
    return "#" + "".join(f"{v:02x}" for v in rgb)


def scheduled_games_table(headers, rows):
    """Three shared light-to-dark blue bands for days; separate white-grey totals."""
    headers=["Name" if x=="Contestant" else x for x in headers]
    day_values = [cell[0] for row in rows for cell in row[1:-1]]
    total_values = [row[-1][0] for row in rows]
    day_min, day_max = (min(day_values), max(day_values)) if day_values else (0, 0)
    total_min, total_max = (min(total_values), max(total_values)) if total_values else (0, 0)
    out = '<table style="border-collapse:collapse;width:100%;color:#000;table-layout:fixed">'
    day_count = max(0, len(headers)-2)
    widths = [30] + ([50/day_count] * day_count if day_count else []) + [20]
    out += "<colgroup>" + "".join(f'<col style="width:{w:.2f}%">' for w in widths) + "</colgroup>"
    out += "<tr>" + "".join(
        '<th style="padding:6px 2px;white-space:nowrap;word-break:normal;background:'+HEADER_BG+';text-align:'+"center"+';color:#29475c;font-size:15px;font-weight:700">'
        + h(x) + "</th>" for i,x in enumerate(headers)) + "</tr>"
    for row in rows:
        out += "<tr>"
        for index, cell in enumerate(row):
            if index == 0:
                value, background = cell, "#fff"
            else:
                # One asterisk per scheduled appearance of an injured player.
                value = str(cell[0]) + ("*" * cell[1] if cell[1] else "")
                if index == len(row)-1:
                    background = gradient(cell[0], total_min, total_max,
                                          [(255,255,255),(175,181,190)])
                else:
                    # All day cells share one range and three equal-width bands.
                    shades = ("#dfedf9", "#a6c8eb", "#5e97cb")
                    if day_max > day_min:
                        fraction = (cell[0] - day_min) / (day_max - day_min)
                        background = shades[min(2, int(fraction * 3))]
                    else:
                        background = shades[1]
            out += ('<td style="padding:5px 2px;border-bottom:1px solid #e4e9ed;'
                    f'background:{background};color:#000;text-align:'
                    + "center" + '">' + stat_text(value) + "</td>")
        out += "</tr>"
    return out + "</table>"


def table(headers, rows, heat=False, compact_header=False):
    out='<table style="border-collapse:collapse;width:100%;color:#000;text-align:left">'
    if headers == ["Contestant","Pts"]:
        out = out.replace("width:100%;", "width:66%;max-width:280px;margin:0 auto;table-layout:fixed;", 1)
        out += '<colgroup><col style="width:60%"><col style="width:40%"></colgroup>'
    matchup = headers == ["Matchup", "Pts", "Rank", "Last 5"]
    text_columns = {i for i,x in enumerate(headers) if x in ("Matchup","Player","Contestant","Name","Interval")}
    if headers == ["Contestant","Pts"]: text_columns.clear()
    if headers == ["Rank","Contestant","Pts","Week","+/-","Behind lead","Behind money"]:
        out = out.replace("width:100%;", "width:100%;table-layout:fixed;font-size:15px;", 1)
        out += '<colgroup>' + "".join(f'<col style="width:{w}%">' for w in TABLE_WIDTHS["standings"]) + "</colgroup>"
    elif headers == ["Player","Pts","Round","Contestant"]:
        out = out.replace("width:100%;", "width:100%;table-layout:fixed;", 1)
        out += '<colgroup>' + "".join(f'<col style="width:{w}%">' for w in TABLE_WIDTHS["picks"]) + "</colgroup>"
    if headers in (["Name","GP","Pts","Pts/GP","Adj. Pts"],["Interval","Pts/GP","Change"]):
        widths=(30,13,13,21,23) if len(headers)==5 else (48,26,26)
        out=out.replace("width:100%;","width:100%;table-layout:fixed;",1)
        out+='<colgroup>'+ "".join(f'<col style="width:{w}%">' for w in widths)+"</colgroup>"
    if matchup:
        # Make matchup / last-five information comfortably readable on phones.
        out += '<colgroup><col style="width:36%"><col style="width:15%"><col style="width:19%"><col style="width:30%"></colgroup>'
        out = out.replace('color:#000;text-align:left">', 'color:#000;text-align:left;table-layout:fixed">', 1)
    display_headers = (["#","Name","Pts","Wk","+/−","−1st","−3rd"] if headers == ["Rank","Contestant","Pts","Week","+/-","Behind lead","Behind money"] else ["Player","Pts","Rnd","Name"] if headers == ["Player","Pts","Round","Contestant"] else headers)
    dense=len(headers)>=5
    header_size=15
    if compact_header:
        # Keep the visual divider between successive matchups without
        # repeating column labels (roughly half the normal header height).
        out += '<tr>' + ''.join(
            '<th style="padding:2px 5px;height:7px;font-size:8px;line-height:7px;background:#e8edf2">&nbsp;</th>'
            for _ in headers) + '</tr>'
    else:
        out += '<tr>' + ''.join(
            '<th style="padding:6px 2px;white-space:nowrap;word-break:normal;background:'+HEADER_BG+';text-align:'+("left" if i in text_columns else "center")+';color:#29475c;font-size:'+str(header_size)+'px;font-weight:700">'+h(x)+'</th>'
            for i,x in enumerate(display_headers)) + '</tr>'
    for i,row in enumerate(rows):
        out += "<tr>"
        for j,v in enumerate(row):
            bg = "#f4f6f8" if i%2 else "#fff"
            if heat and j and isinstance(v,tuple):
                count,injured=v
                bg=f"rgb({255-int(min(count,12)*6)},{255-int(min(count,12)*2)},{255-int(min(count,12)*3)})"
                v=str(count)+(f" ({injured})" if injured else "")
            cell = str(v) if isinstance(v,Markup) else stat_text(v)
            if headers[j]=="Pts": cell="<strong>"+cell+"</strong>"
            alignment = ";text-align:left" if j in text_columns else ";text-align:center"
            out+=f'<td style="padding:5px 2px;border-bottom:1px solid #e4e9ed;background:{bg};color:#000{alignment}">'+cell+'</td>'
        out += "</tr>"
    return out+"</table>"

def leaders(values, positive=False):
    if not values or (positive and max(values.values())<=0): return "N/A"
    best=max(values.values())
    return " & ".join(sorted(n for n,v in values.items() if v==best)) + f" — {best} pts"

def move_text(s, all_moves=False):
    moves=s["moves"]
    selected=[n for n,v in moves.items() if v!=0 and (all_moves or v==max(moves.values())>0)]
    groups=defaultdict(list)
    for n in sorted(selected,key=lambda n:(-moves[n],n)):
        groups[moves[n]].append(f"{n} ({ordinal(s['rb'][n])} to {ordinal(s['ra'][n])})")
    lines=[]
    for change,names in groups.items():
        joined=names[0] if len(names)==1 else ", ".join(names[:-1])+" and "+names[-1]
        lines.append(f"{joined} {'climbed' if change>0 else 'fell'} {abs(change)} {'spot' if abs(change)==1 else 'spots'}.")
    return " ".join(lines) or "N/A"

def performance_html(rows, by_name=None):
    if not rows: return para("N/A")
    groups=defaultdict(list)
    for x in rows: groups[str(x[-1])].append(x)
    out=[]
    for day,items in sorted(groups.items(),reverse=True):
        label=dt.date.fromisoformat(day).strftime("%A, %b %d").replace(" 0"," ")
        parts=[]
        for x in sorted(items,key=lambda x:(-x[0],x[1])):
            name=trailing_logo(x[1],by_name.get(x[1])) if by_name is not None else h(x[1])
            parts.append(name+stat_text(f" — {x[0]} {'pt' if x[0]==1 else 'pts'}"))
        out.append('<p style="margin:0 0 18px;line-height:22px;mso-line-height-rule:exactly"><strong>'+h(label)+"</strong><br>"+"<br>".join(parts)+"</p>")
    return "".join(out)

def peak(rows):
    if not rows or max(x[0] for x in rows)<=0: return "N/A"
    best=max(x[0] for x in rows)
    return "; ".join(f"{x[1]} — {x[0]} pts ({dt.date.fromisoformat(str(x[-1])):%a, %b %d})" for x in sorted(rows) if x[0]==best)

def peak_players_html(rows, by_name):
    if not rows or max(x[0] for x in rows)<=0: return para("N/A")
    best=max(x[0] for x in rows)
    return performance_html([x for x in rows if x[0]==best],by_name)

def render_period(s,weekly=False,played=True):
    out=section("Week in Review" if weekly else f"{s['first']:%A}–{s['last']:%A} Review")+para(f"{s['first']:%b %d}–{s['last']:%b %d}")
    by_name={p["name"]:p["team"] for p in s["players"]}
    if weekly:
        order=s["ordered"]
        cutoff=s["delta"][order[min(2,len(order)-1)]] if order else 0
        out+=subheading("Top 3 Contestants of the Week")+(table(["Contestant","Pts"],[(n,s["delta"][n]) for n in order if s["delta"][n]>=cutoff]) if played else para("N/A"))
        picks=sorted((p for p in s["rounds"] if p and p["points"]>0),key=player_key)
        if picks:
            out+=subheading("Top 12 Picks of the Week")+para("Best player this week per draft round, sorted by points.")
    else:
        out+=field("Top Contestant",leaders(s["delta"],True) if played else "N/A")
        picks=top_picks(s["players"])
        if picks:
            out+=subheading(f"Top {len(picks)} Picks")
    if picks:
        out+=table(["Player","Pts","Round","Contestant"],[(player_label(p["name"],p["team"]),p["points"],p["round"] if p["round"] is not None else "—",p["owner"]) for p in picks])
    if weekly:
        # Both highlights use player logo information from the reporting roster.
        out+=subheading("Most Points by a Player in One Day")+peak_players_html(s["pd"],by_name)
        rows=[(v,n,d) for (n,d),v in s["cd"].items() if v>0]
        out+=subheading("Most Points by a Contestant in One Day")+performance_html([x for x in rows if x[0]==max(y[0] for y in rows)])
        pace=s["pace"]
        out+=field("Best Jump in Scoring Pace this Week"," & ".join(sorted(n for n,v in pace.items() if v==max(pace.values()))) if pace and max(pace.values())>0 else "N/A")
        out+=field("Biggest Standings Changes this Week",move_text(s,True))
        out+=section("Current Standings")+table(["Rank","Contestant","Pts","Week","+/-","Behind lead","Behind money"],[(s["ra"][n],n,s["after"][n],s["delta"][n],f"{s['moves'][n]:+d}" if s["moves"][n] else "—",max(s["after"].values())-s["after"][n],max(0,sorted(s["after"].values(),reverse=True)[min(2,len(s["after"])-1)]-s["after"][n])) for n in sorted(s["names"],key=lambda n:(s["ra"][n],n))])
        out+=para("−1st and −3rd: points behind first and third place, respectively.")
    else:
        hits=[x for x in s["pd"] if x[0]>=4]
        if hits:
            out+=subheading("4+ Point Performances")+performance_html(hits,by_name)
        out+=field("Biggest Climb in Standings",move_text(s))
    return out

def compact_injury_status(status):
    if not isinstance(status, str):
        return ""
    key = re.sub(r"[^a-z0-9]", "", status.lower())
    return {
        "daytoday":"DTD", "dtd":"DTD", "dd":"DTD",
        "injuredreserve":"IR", "ir":"IR",
        "longterminjuredreserve":"LTIR", "longterminjured":"LTIR", "ltir":"LTIR",
        "irnonroster":"IR-NR", "injuredreservenonroster":"IR-NR",
        "injurednonroster":"IR-NR", "nonroster":"IR-NR", "irnr":"IR-NR",
        "out":"OUT", "o":"OUT", "questionable":"Q", "doubtful":"D",
        "gametimedecision":"GTD", "gtd":"GTD", "probable":"P",
    }.get(key, "")


def noninjury_status(status):
    if not isinstance(status, str):
        return None
    key = re.sub(r"[^a-z0-9]", "", status.lower())
    return {
        "suspended":"SUSP", "suspension":"SUSP", "susp":"SUSP",
        "healthyscratch":"HS", "scratch":"HS", "scratched":"HS", "hs":"HS",
        "rest":"REST", "restday":"REST", "loadmanagement":"REST",
        "personal":"PERS", "personalabsence":"PERS", "personalreasons":"PERS",
        "personalreason":"PERS", "leaveofabsence":"LOA", "loa":"LOA",
        "bereavement":"PERS", "noninjury":"", "noninjuryrelated":"",
    }.get(key, None)


def season_player_label(name, games, cutoff, injured=False):
    """Regular-season goals and assists through the report cutoff."""
    eligible=[g for g in games if g["gameDate"]<=str(cutoff)]
    goals=sum(int(g["goals"]) for g in eligible)
    assists=sum(int(g["assists"]) for g in eligible)
    label = f"{name} ({goals}-{assists})"
    if not injured:
        return label
    noninjury = noninjury_status(injured)
    if noninjury is not None:
        return label + " 🪑" + (" " + noninjury if noninjury else "")
    status = compact_injury_status(injured)
    return label + " 🩼" + (" " + status if status else "")


def completed_player_labels(players, logs):
    """Index actual player appearances by NHL game ID and team."""
    labels=defaultdict(list)
    for p in players:
        for g in logs[p["playerId"]]:
            if not in_roster(p,g.get("gameDate")):
                continue
            labels[(g["gameId"],g["teamAbbrev"])].append(f'{p["name"]} ({int(g["goals"])}-{int(g["assists"])})')
    return labels


def matchup_player_html(label):
    name, sep, stats = label.rpartition(" (")
    if not sep:
        for icon in ("🩼","🪑"):
            if " "+icon in label:
                name, status = label.split(" "+icon,1)
                return "<strong>"+h(name)+"</strong> "+h(icon+status)
        return "<strong>"+stat_text(label)+"</strong>"
    return "<strong>"+h(name)+"</strong> "+stat_text("("+stats)


def result_player_html(labels, game_id, team):
    names=sorted(labels.get((game_id,team),[]))
    if not names: return ""
    return '<div style="font-size:13px;line-height:1.4;color:#173b55;font-weight:400;padding-top:3px;white-space:normal">'+ "<br>".join(matchup_player_html(n) for n in names)+"</div>"


def render_results(games, player_labels=None):
    """Headerless home-score-away scoreboard, centred on the score dash.

    Use fixed-width score halves so the dash stays horizontally centred even
    for multi-digit scores. OT/SO is placed beneath the score, not beside it.
    """
    if not games:
        return para("No NHL games played.")
    out = '<table role="presentation" style="width:100%;border-collapse:collapse;color:#000;table-layout:fixed">'
    player_labels=player_labels or {}
    for index, g in enumerate(games):
        home, away = g["homeTeam"], g["awayTeam"]
        home_score, away_score = home.get("score"), away.get("score")
        if (type(home_score) is not int or type(away_score) is not int
                or home_score < 0 or away_score < 0):
            raise ValueError("Completed NHL game is missing valid scores")
        typ = g.get("gameOutcome", {}).get("lastPeriodType")
        suffix = (f'<span style="display:block;font-size:15px;line-height:20px;'
                  f'text-align:center;color:#000">{h(typ)}</span>'
                  if typ in ("OT", "SO") else "")
        home_text = f"<strong>{home_score}</strong>" if home_score > away_score else str(home_score)
        away_text = f"<strong>{away_score}</strong>" if away_score > home_score else str(away_score)
        score = (
            '<div style="white-space:nowrap;text-align:center;color:#000">'
            '<span style="display:inline-block;width:22px;text-align:right">'
            + home_text
            + '</span><span style="display:inline-block;width:12px;text-align:center">–</span>'
            + '<span style="display:inline-block;width:22px;text-align:left">'
            + away_text + '</span></div>' + suffix
        )
        background = "#f4f6f8" if index % 2 else "#fff"
        cell_style = f"padding:5px 2px;vertical-align:top;border-bottom:1px solid #e4e9ed;background:{background};color:#000;"
        out += (
            '<tr>'
            + f'<td style="{cell_style}width:40%;text-align:center;white-space:normal">'
            + trailing_logo(home["abbrev"],home["abbrev"]) + result_player_html(player_labels,g.get("id"),home["abbrev"]) + '</td>'
            + f'<td style="{cell_style}width:20%;text-align:center;white-space:nowrap">'
            + score + '</td>'
            + f'<td style="{cell_style}width:40%;text-align:center;white-space:normal">'
            + trailing_logo(away["abbrev"],away["abbrev"]) + result_player_html(player_labels,g.get("id"),away["abbrev"]) + '</td>'
            + '</tr>'
        )
    return out + "</table>"

def box_highlights(g):
    b=fetch(API+f"gamecenter/{g['id']}/boxscore")
    rows=b["playerByGameStats"]
    out=[]
    for side in ("homeTeam","awayTeam"):
        team=g[side]["abbrev"]
        players=[p for group in ("forwards","defense","goalies") for p in rows[side].get(group,[])]
        surnames=defaultdict(set)
        for p in players:
            name=p["name"]["default"]
            surname=re.sub(r"^(?:[^\s.]+\.\s*)+", "", name).strip()
            surnames[surname.casefold()].add(p.get("playerId",name))
        for group in ("forwards","defense"):
            for p in rows[side][group]:
                goals=int(p["goals"]); pts=int(p["points"])
                if goals>=3 or pts>=4:
                    name=p["name"]["default"]
                    surname=re.sub(r"^(?:[^\s.]+\.\s*)+", "", name).strip()
                    label=name if len(surnames[surname.casefold()])>1 else surname
                    out.append((label,goals,pts,team))
    return out

def render_upcoming(games, stats, personal_teams):
    if not games:
        return para("No NHL games scheduled.")
    out = '<table role="presentation" style="width:100%;border-collapse:collapse;table-layout:fixed;color:#000">'
    out += '<tr><th style="width:50%;text-align:center;vertical-align:top">Away</th><th style="width:50%;text-align:center;vertical-align:top">Home</th></tr>'
    for index, game in enumerate(games):
        background = "#f4f6f8" if index % 2 else "#fff"
        out += "<tr>"
        for side in ("awayTeam", "homeTeam"):
            team = game[side]["abbrev"]
            pts, rank, record = stats.get(team, ("N/A",)*3)
            pts = f"{pts} pts" if isinstance(pts, int) else "N/A"
            out += f'<td valign="top" align="center" style="width:50%;padding:5px 2px;vertical-align:top;text-align:center;border-bottom:1px solid #e4e9ed;background:{background};color:#000">'
            out += trailing_logo(team, team)
            out += '<div style="font-size:13px;line-height:18px;color:#000">' + stat_text(f"{pts} | {rank} | {record}") + '</div>'
            names = sorted(personal_teams.get(team, []))
            if names:
                out += '<div style="font-size:13px;line-height:1.4;color:#173b55;font-weight:400;padding-top:3px;white-space:normal">' + "<br>".join(matchup_player_html(n) for n in names) + '</div>'
            out += "</td>"
        out += "</tr>"
    return out + "</table>"


def team_stats(day, teams):
    standings=fetch(API+f"standings/{day}")["standings"]
    by={x["teamAbbrev"]["default"]:x for x in standings}
    def one(team):
        x=by.get(team,{})
        schedule=fetch(API+f"club-schedule-season/{team}/{SEASON}")["games"]
        games=sorted((g for g in schedule if g["gameType"]==2 and g["gameDate"]<=str(day) and g["gameState"] in ("OFF","FINAL")),key=lambda g:g["gameDate"])[-5:]
        w=l=o=0
        for g in games:
            a,b=g["awayTeam"],g["homeTeam"]
            own,opp=(a,b) if a["abbrev"]==team else (b,a)
            if own["score"]>opp["score"]: w+=1
            elif g.get("gameOutcome",{}).get("lastPeriodType") in ("OT","SO"): o+=1
            elif g.get("gameOutcome",{}).get("lastPeriodType")=="REG": l+=1
            else: return team,(x.get("points","N/A"),ordinal(x.get("leagueSequence")),"N/A")
        return team,(x.get("points","N/A"),ordinal(x.get("leagueSequence")),f"{w}-{l}-{o}" if games else "N/A")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        return dict(ex.map(one,sorted(teams)))

def team_highlights(past):
    """Use only completed regular-season games strictly before each game date."""
    teams={g[side]["abbrev"] for _,g in past for side in ("homeTeam","awayTeam")}
    def history(team):
        try:
            games=fetch(API+f"club-schedule-season/{team}/{SEASON}")["games"]
            rows=[]
            for g in games:
                if g["gameType"]!=2 or g["gameState"] not in ("OFF","FINAL"): continue
                a,b=g["awayTeam"],g["homeTeam"]
                own,opp=(a,b) if a["abbrev"]==team else (b,a)
                won=own["score"]>opp["score"]
                period=g.get("gameOutcome",{}).get("lastPeriodType")
                if own["score"]==opp["score"] or period not in ("REG","OT","SO"): raise ValueError
                rows.append((g["gameDate"],won,2 if won else int(period in ("OT","SO"))))
            return team,sorted(rows)
        except (KeyError,TypeError,ValueError,RuntimeError,OSError):
            return team,None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        histories=dict(ex.map(history,sorted(teams)))
    def prior(team,d):
        rows=histories.get(team)
        if rows is None: return None,None
        rows=[r for r in rows if r[0]<str(d)]
        streak=0
        if rows:
            for r in reversed(rows):
                if r[1]!=rows[-1][1]: break
                streak+=1
            if not rows[-1][1]: streak=-streak
        return sum(r[2] for r in rows),streak
    events=defaultdict(list)
    for d,g in past:
        a,b=g["awayTeam"],g["homeTeam"]
        w,l=(a,b) if a["score"]>b["score"] else (b,a)
        wt,lt=w["abbrev"],l["abbrev"]
        wp,ws=prior(wt,d); lp,ls=prior(lt,d)
        flags=[]
        if w["score"]-l["score"]>=5: flags.append("blowout")
        if wp is not None and lp is not None and lp>0 and 10*wp<7*lp: flags.append("upset")
        if ws is not None and ws<=-5: flags.append("losing")
        if ls is not None and ls>=5: flags.append("winning")
        if flags: events[d].append((wt,lt,w["score"],l["score"],wp,lp,ws,ls,tuple(flags),g["id"],g.get("gameOutcome",{}).get("lastPeriodType","REG")))
    return events

def blowout_verb(margin, game_id):
    verbs = ("annihilated", "demolished", "humbled", "steamrolled") if margin >= 7 else ("routed", "crushed", "dominated", "trounced", "overwhelmed", "cruised past", "blew out")
    return verbs[game_id % len(verbs)]


def render_team_highlights(events):
    groups=defaultdict(list)
    for event in events: groups[event[8]].append(event)
    sentences=[]
    def join(items):
        return items[0] if len(items)==1 else ", ".join(items[:-1])+" and "+items[-1]
    def score(row):
        return f"{row[2]}–{row[3]}"+(f" ({row[10]})" if row[10] in ("OT","SO") else "")
    for flags,rows in groups.items():
        if flags==("blowout",):
            sentences.append(join([f"{r[0]} {blowout_verb(r[2]-r[3], r[9])} {r[1]} {score(r)}" for r in rows])+".")
        elif flags==("upset",):
            if len(rows)>1:
                sentences.append("Upset wins included "+join([f"{r[0]} over {r[1]} ({score(r)})" if r[10]=="REG" else f"{r[0]} over {r[1]}, {score(r)}" for r in rows])+".")
            else:
                r=rows[0]
                w,l=r[:2]
                patterns=(f"{w} upset {l} by a score of {score(r)}.",f"{l} suffered an upset {score(r)} loss to {w}.",f"{w} pulled off a {score(r)} upset against {l}.")
                sentences.append(patterns[r[9]%len(patterns)])
        elif flags==("losing",):
            sentences.append(join([f"{w} ended a {abs(ws)}-game losing streak against {l} ({a}–{b})" for w,l,a,b,wp,lp,ws,*_ in rows])+".")
        elif flags==("winning",):
            sentences.append(join([f"{w} ended {l}'s {ls}-game winning streak ({a}–{b})" for w,l,a,b,wp,lp,ws,ls,*_ in rows])+".")
        else:
            for w,l,a,b,wp,lp,ws,ls,flags,ident,period in rows:
                details=[]
                if "upset" in flags: details.append("an upset")
                if "losing" in flags: details.append(f"ending its {abs(ws)}-game losing streak")
                if "winning" in flags: details.append(f"ending {l}'s {ls}-game winning streak")
                suffix=f" ({period})" if period in ("OT","SO") else ""
                verb = blowout_verb(a-b, ident) if "blowout" in flags else "defeated"
                sentences.append(f"{w} {verb} {l} {a}–{b}{suffix}: "+join(details)+".")
    prose=" ".join(sentences)
    tokens={team for event in events for team in event[:2]}
    pattern=r"\b(?:"+"|".join(re.escape(team) for team in sorted(tokens))+r")\b" if tokens else None
    if pattern: prose=re.sub(pattern,lambda m: trailing_logo(m.group(),m.group()),prose)
    # Style score tokens only in text segments, never in image attributes.
    return "".join(part if part.startswith("<") else re.sub(r"\b\d+–\d+(?: \((?:OT|SO)\))?",lambda m: '<span style="font-family:Arial,Helvetica,sans-serif;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap;color:#173b55">'+m.group()+"</span>",part) for part in re.split(r"(<[^>]+>)",prose))

def efficiency_table(pool,logs,first,last):
    totals=[]
    for contestant in pool["contestants"]:
        games=[g for p in roster_players(contestant) for g in logs[p["playerId"]]
               if str(first)<=g["gameDate"]<=str(last) and in_roster(p,g["gameDate"])]
        totals.append((contestant["name"],len(games),sum(g["points"] for g in games)))
    average=sum(gp for _,gp,_ in totals)/len(totals) if totals else 0
    rows=[]
    for name,gp,pts in sorted(totals,key=lambda x:(-(x[2]/x[1] if x[1] else -1),-x[2],x[0])):
        rows.append((name,gp,pts,f"{pts/gp:.2f}" if gp else "N/A",f"{pts/gp*average:.1f}" if gp else "N/A"))
    return subheading("Scoring Efficiency")+table(["Name","GP","Pts","Pts/GP","Adj. Pts"],rows)+note("GP = player-games. Adj. Pts = Pts/GP × average GP.")

def scoring_paces(games,last):
    opener=dt.date(2026,9,29)
    elapsed=(last-opener).days+1
    windows=[("Last 7 days",last-6*DAY,7),("Last 4 weeks",last-27*DAY,28),("Last 10 weeks",last-69*DAY,70)]
    for label,start in (("Since Christmas",dt.date(2026,12,26)),("Since All-Stars",dt.date(2027,2,8))):
        if last>=start+6*DAY:
            windows.append((label,start,(last-start).days+1))
    rows=[]
    for label,start,length in windows:
        if not label.startswith("Since ") and elapsed*2<3*length: continue
        recent=[g for g in games if str(start)<=g["gameDate"]<=str(last)]
        prior=[g for g in games if str(opener)<=g["gameDate"]<str(start)]
        if not recent or not prior: continue
        baseline=sum(g["points"] for g in prior)/len(prior)
        if not baseline: continue
        pace=sum(g["points"] for g in recent)/len(recent)
        change=100*(pace/baseline-1)
        color="#237344" if change>0 else "#a52d35" if change<0 else "#000"
        rows.append((label,f"{pace:.2f}",Markup(f'<span style="color:{color};font-weight:600">{change:+.1f}%</span>')))
    return rows

def build_report(pool,day,format_test=False,personalize=None,diagnostic=False):
    first,last,future=windows(day)
    if pool["end"]<str(last): raise ValueError("Stale checkpoint")
    roster=[p for c in pool["contestants"] for p in c["players"]]
    if len(roster)!=132 or len({p["playerId"] for p in roster})!=132: raise ValueError("Invalid roster")
    draft=json.loads((Path(__file__).parent/"scripts/draft.json").read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        if pool.get("rosterState",{}).get("amendments"):
            if pool["leagueScoring"]["through"]!=pool["end"]:
                raise ValueError("Stale official roster scoring")
            player_ids={p["playerId"] for c in pool["contestants"] for p in roster_players(c)}
            logs=available_players(pool["leagueScoring"],player_ids)
        else:
            logs=dict(ex.map(game_log,roster))
        all_days=dates(first,future)
        slate=dict(zip(all_days,ex.map(score_day,all_days)))
        past=[(d,g) for d in dates(first,last) for g in slate[d]]
        if any(g["gameState"] not in ("OFF","FINAL") for d,g in past): raise ValueError("Incomplete results")
        highlights=list(ex.map(box_highlights,[g for d,g in past]))
    out=('<div style="text-align:center;padding:17px 0 10px;border-bottom:1px solid #d8e2e9">' 
         '<div style="font-size:24px;font-weight:700;letter-spacing:.4px;color:#173b55">BAT’S POOL 2027</div>'
         '<div style="font-size:15px;color:#587084;margin-top:5px">' + h(SUBJECTS[day.weekday()]) +
         f' &bull; {day:%B %d, %Y}</div></div>') + para(f"Good morning and Happy {day:%A}!")
    if day.weekday()==6: out+=para("(The Week in Review follows below)")
    out+='<div style="text-align:left;font-size:15px;line-height:normal">'
    by_day=defaultdict(list)
    for (d,g),hits in zip(past,highlights):
        by_day[d].extend(hits)
    team_events=team_highlights(past)
    paragraphs=[]
    for d in reversed(dates(first,last)):
        games=slate[d]
        hits=by_day[d]
        goals=sum(g["homeTeam"]["score"]+g["awayTeam"]["score"]-(g.get("gameOutcome",{}).get("lastPeriodType")=="SO") for g in games)
        when="Last night" if d==last else f"On {d:%A}"
        game_count="one" if len(games)==1 else str(len(games))
        goal_count="no" if goals==0 else "one" if goals==1 else str(goals)
        intro=(f"{when}, {game_count} NHL {'game was' if len(games)==1 else 'games were'} played, with {goal_count} {'goal' if goals==1 else 'goals'} scored." if games else f"{when}, no NHL games were played.")
        clauses=[]
        tiers=defaultdict(list)
        hat_tricks=defaultdict(list)
        for name,goals,pts,team in hits:
            tag=trailing_logo(name,team)
            if goals==3:
                hat_tricks[pts].append(tag)
            elif goals>3:
                achievement="scored a hat trick" if goals==3 else "scored "+stat_text(f"{goals} goals")
                if pts>goals: achievement+=" as part of a "+stat_text(f"{pts}-point performance")
                clauses.append((pts,tag+" "+achievement))
            else:
                tiers[pts].append(tag)
        for pts,names in hat_tricks.items():
            names=sorted(names)
            joined=names[0] if len(names)==1 else ", ".join(names[:-1])+" and "+names[-1]
            achievement=(" each" if len(names)>1 else "")+" scored a hat trick"
            if pts>3: achievement+=" as part of a "+stat_text(f"{pts}-point performance")
            clauses.append((pts,joined+achievement))
        for pts,names in tiers.items():
            names=sorted(names)
            joined=names[0] if len(names)==1 else ", ".join(names[:-1])+" and "+names[-1]
            clauses.append((pts,joined+(" each" if len(names)>1 else "")+" recorded "+stat_text(f"{pts} points")))
        ordered=[s for _,s in sorted(clauses,key=lambda x:-x[0])]
        if ordered: intro+=" "+"; ".join(ordered)+"."
        paragraphs.append('<p style="margin:0 0 1em;line-height:normal">'+intro+"</p>")
        if team_events[d]: paragraphs.append('<p style="margin:0 0 1em;line-height:normal">'+render_team_highlights(team_events[d])+"</p>")
    out+="".join(paragraphs)+para("Here’s what happened in the pool:")+"</div>"
    # Centre all non-table content following the introduction, retaining
    # table-specific alignment for player names, scores, and numeric cells.
    out+='<div style="text-align:center">'
    s=summarize(pool,logs,first,last,draft,diagnostic)
    out+=render_period(s,played=bool(past))
    out+=efficiency_table(pool,logs,first,last)
    if day.weekday()==6:
        week=summarize(pool,logs,day-7*DAY,last,draft,diagnostic)
        out+=render_period(week,True,any(p["points"] for p in week["players"]))
        out+=efficiency_table(pool,logs,day-7*DAY,last)
    if diagnostic:
        rows=s['discrepancies']+(week['discrepancies'] if day.weekday()==6 else [])
        out=section('Diagnostic test — unreconciled statistics')+para('Dashboard and NHL game-log totals may differ. Injury indicators reflect the saved checkpoint.')+table(['Contestant','Period','Dashboard','NHL','Difference'],rows)+out
    personal_players=[]
    personal_active=[]
    if personalize:
        matches=[c for c in pool["contestants"] if c["name"].casefold()==personalize.casefold()]
        if len(matches)!=1: raise ValueError("Personalized contestant not uniquely identified")
        personal_players=roster_players(matches[0])
        personal_active=current_players(matches[0],str(last))
    if personal_players:
        start=day-7*DAY if day.weekday()==6 else first
        credited=[g for p in personal_players for g in logs[p["playerId"]] if in_roster(p,g["gameDate"])]
        games=[g for g in credited if str(start)<=g["gameDate"]<=str(last)]
        goals=sum(g.get("goals",0) for g in games); assists=sum(g.get("assists",0) for g in games)
        pace_rows=scoring_paces(credited,last)
        board_now={p["id"]:p for p in pool.get("playerBoard",{}).get("rows",[]) if p.get("current",True)}
        injuries=str(sum(bool(board_now.get(p["playerId"],{}).get("injury")) and noninjury_status(board_now.get(p["playerId"],{}).get("injury")) is None for p in personal_active)) if pool["end"]==str(last) else "N/A"
        out+=section("Your Players")+table(["Points","Goals","Assists"],[[Markup(f"<strong>{goals+assists}</strong>"),goals,assists]])+ (subheading("Scoring Pace vs Earlier Season")+table(["Interval","Pts/GP","Change"],pace_rows)+note("Points per player-game vs preceding season.") if pace_rows else "")+para(f"Injured players: {injuries} of {len(personal_active)}")
    labels=completed_player_labels(personal_players,logs)
    personal_by_id={p["playerId"]:p for p in personal_players}
    for absence in pool.get("playerBoard",{}).get("absenceRecords",[]):
        player=personal_by_id.get(absence["playerId"])
        if player and str(first)<=absence["date"]<=str(last) and in_roster(player,absence["date"]):
            labels[(absence["gameId"],absence["team"])].append(player["name"]+" "+absence["icon"]+" "+absence["code"])
    out+=section("Around the NHL")
    if personalize: out+=note("Game stats: (G-A); 🩼 injury; 🪑 absence (UNK: reason unknown).")
    for d in dates(first,last):
        out+=subheading(f"{d:%A}")
        out+=render_results(slate[d],labels)
    out+=section("Looking Ahead")+para(f"{day:%b %d}–{future:%b %d}")
    upcoming=dates(day,future)
    teams_by_day={d:{g[side]["abbrev"] for g in slate[d] for side in ("homeTeam","awayTeam")} for d in upcoming}
    board={p["id"]:p for p in pool.get("playerBoard",{}).get("rows",[]) if p.get("current",True)}
    rows=[]
    for c in sorted(pool["contestants"],key=lambda c:(s["ra"][c["name"]],c["name"])):
        counts=[]
        for d in upcoming:
            eligible=[]
            for p in current_players(c,str(last)):
                ident=p["playerId"]; old=[g for g in logs[ident] if g["gameDate"]<=str(last)]
                info=board.get(ident,{})
                team=info.get("team") if pool["end"]==str(last) else None
                team=team or (max(old,key=lambda g:g["gameDate"]).get("teamAbbrev") if old else None) or draft.get(str(ident),(None,None,p.get("team","")))[2]
                if team in teams_by_day[d]: eligible.append(info)
            counts.append((len(eligible),sum(bool(p.get("injury")) and noninjury_status(p.get("injury")) is None for p in eligible) if format_test or pool["end"]==str(last) else 0))
        rows.append([c["name"],*counts,(sum(x[0] for x in counts),sum(x[1] for x in counts))])
    out+=subheading("Scheduled Player Games")+scheduled_games_table(["Contestant",*[d.strftime("%a") for d in upcoming],"Total"],rows)+para("* indicates an injured player." if format_test or pool["end"]==str(last) else "Historical replay: injury indicators may not reflect the original report date. Scheduled appearances are not guaranteed participation.")
    clubs=set().union(*teams_by_day.values())
    stats=team_stats(last,clubs) if clubs else {}
    out+=subheading("Upcoming NHL Games")+note("Last 5: W-L-OTL")
    personal_teams=defaultdict(list)
    if personalize:
        for p in personal_active:
            ident=p["playerId"]; info=board.get(ident,{})
            old=[g for g in logs[ident] if g["gameDate"]<=str(last)]
            team=(info.get("team") if pool["end"]==str(last) else None) or (max(old,key=lambda g:g["gameDate"]).get("teamAbbrev") if old else None) or draft.get(str(ident),(None,None,p.get("team","")))[2]
            personal_teams[team].append(season_player_label(p["name"],logs[ident],last,info.get("injury") if (format_test or pool["end"]==str(last)) else False))
        out+=note("Season stats: (G-A)")
    for d in upcoming:
        out+=subheading(f"{d:%A}")
        out+=render_upcoming(slate[d],stats,personal_teams)
    out+=(
        "<div style='border-top:1px solid #e4e9ed;margin-top:24px;padding-top:14px'>"
        f"<p style='margin:0 0 10px'><a href='{DASHBOARD}'><strong>Explore the new Batspool2027 dashboard</strong></a>"
        "<br>Built specifically for our pool, with detailed analysis, interactive charts, tables and visuals beyond the official standings.</p>"
        f"<p style='margin:0 0 12px'><a href='{POOL_URL}'>Official pool standings on PickupHockey</a></p>"
        "<p style='font-size:13px;color:#587084;margin:0;line-height:1.4'>"
        "<a href='https://tally.so/r/kbyEJr'>Unsubscribe</a> from these reports.</p></div>"
    )
    out+="</div>"
    return SUBJECTS[day.weekday()]+" | Batspool2027", "<html><body style='font-family:Arial,Helvetica,sans-serif;font-size:15px;font-variant-numeric:tabular-nums;line-height:22px;color:#223140;max-width:660px;margin:auto;padding:12px 12px'>"+out+"</body></html>"

def subscribed_recipients(mapping, recipients, names):
    """Validate only active subscriptions; unused address-book entries are inert."""
    if not isinstance(mapping, dict) or not recipients or len(set(recipients)) != len(recipients):
        raise ValueError("Invalid private recipient configuration")
    if any(not isinstance(address, str) or not address or "@" not in address for address in recipients):
        raise ValueError("Invalid private recipient configuration")
    if any(address not in mapping or not isinstance(mapping[address], str) or mapping[address] not in names for address in recipients):
        raise ValueError("Invalid private recipient configuration")
    if len({mapping[address] for address in recipients}) != len(recipients):
        raise ValueError("Invalid private recipient configuration")
    return {address: mapping[address] for address in sorted(recipients)}


def recipient_message_id(day, recipient):
    # Stable even when subscriptions are added or removed. No address in header.
    import hashlib
    import hmac
    key = os.environ["LIVE_STATE_KEY"].encode()
    digest = hmac.new(key, recipient.encode(), hashlib.sha256).hexdigest()[:32]
    return f"<batspool-{day}-recipient-{digest}@gmail.com>"


def sent_message_exists(password, message_id):
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as imap:
        imap.login(SENDER, password)
        status, _ = imap.select('"[Gmail]/Sent Mail"', readonly=True)
        if status != "OK":
            raise RuntimeError("Cannot open Gmail Sent Mail")
        status, data = imap.search(None, "HEADER", "Message-ID", message_id)
        if status != "OK":
            raise RuntimeError("Cannot verify prior delivery")
        return bool(data[0])


def send_production_reports(args, pool, day, mapping):
    password = os.environ["GMAIL_APP_PASSWORD"]
    pending = []
    for recipient, contestant in sorted(mapping.items()):
        message_id = recipient_message_id(day, recipient)
        if not sent_message_exists(password, message_id):
            pending.append((recipient, contestant, message_id))

    print(f"Production newsletter {day}: {len(mapping)} expected, "
          f"{len(mapping) - len(pending)} already in Gmail Sent")
    reports = [
        (recipient, message_id, *build_report(pool, day, personalize=contestant))
        for recipient, contestant, message_id in pending
    ]
    failures = 0
    for recipient, message_id, subject, body in reports:
        try:
            deliver(args, day, subject, body, (recipient,), message_id)
        except (OSError, imaplib.IMAP4.error, RuntimeError) as error:
            failures += 1
            print(f"::warning::Individual report could not be confirmed ({type(error).__name__})")
    print(f"Production newsletter {day}: {len(mapping) - failures}/{len(mapping)} confirmed in Gmail Sent")
    status_path = getattr(args, "delivery_status", None)
    if status_path is not None:
        status = {
            "date": day.isoformat(),
            "through": pool["end"],
            "run_id": os.environ["GITHUB_RUN_ID"],
            "run_attempt": os.environ["GITHUB_RUN_ATTEMPT"],
            "expected": len(mapping),
            "confirmed": len(mapping) - failures,
            "checked_at": dt.datetime.now(TZ).isoformat(),
            "sent_this_attempt": len(pending) - failures,
        }
        status_path.write_text(json.dumps(status, sort_keys=True) + "\n", encoding="utf-8")
    if failures:
        raise RuntimeError("Delivery incomplete; retry checks Gmail Sent before sending")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--checkpoint",required=True,type=Path)
    parser.add_argument("--report-date",type=dt.date.fromisoformat)
    parser.add_argument("--delivery-day", type=dt.date.fromisoformat,
                        help="Toronto report date for an automated production run")
    parser.add_argument("--delivery-status", type=Path)
    parser.add_argument("--send",action="store_true")
    parser.add_argument("--draft",action="store_true")
    parser.add_argument("--diagnostic",action="store_true")
    parser.add_argument("--test",action="store_true")
    parser.add_argument("--format-test",action="store_true",help="Render production formatting with available injury data; send only to the sender.")
    parser.add_argument("--personalize",help="Contestant name for a sender-only formatting preview")
    parser.add_argument("--preview",type=Path)
    args=parser.parse_args()
    if args.diagnostic and (not args.format_test or args.draft): parser.error("Diagnostic requires sender-only format test")
    if args.personalize and not args.format_test: parser.error("--personalize requires --format-test")
    if args.delivery_status and not args.delivery_day: parser.error("--delivery-status requires --delivery-day")
    if args.delivery_day and (not args.send or args.draft or args.report_date or args.format_test or args.test):
        parser.error("--delivery-day requires a current production send")
    now=dt.datetime.now(TZ)
    if args.delivery_day and (now.date() != args.delivery_day or now.weekday() not in SUBJECTS
                              or now.time() < dt.time(7, 30)):
        print(f"Production newsletter {args.delivery_day}: delivery deferred outside the eligible report day or time")
        return
    pool=json.loads(args.checkpoint.read_text())
    day=args.report_date or now.date()
    if (args.test or args.format_test) and not args.report_date:
        day=dt.date.fromisoformat(pool["end"])+DAY
        while day.weekday() not in SUBJECTS: day-=DAY
    production = (args.send or args.draft) and not args.format_test
    if production and (pool["end"] != str(day - DAY) or pool.get("playerBoard", {}).get("injuryDate") != str(day)):
        if args.delivery_day:
            print(f"Production newsletter {day}: delivery deferred until scoring and injuries are current")
            return
        raise ValueError("Report checkpoint or injury data not current")
    pool=relabel(pool,live_names(pool))
    if production:
        try:
            names={c["name"] for c in pool["contestants"]}
            mapping=subscribed_recipients(json.loads(os.environ["REPORT_RECIPIENT_MAP"]), RECIPIENTS, names)
        except (KeyError, ValueError, TypeError):
            raise ValueError("Invalid private recipient configuration") from None
        if args.test: raise ValueError("Use sender-only format test")
        if not args.draft:
            send_production_reports(args, pool, day, mapping)
            return
        reports=[(recipient,*build_report(pool,day,personalize=mapping[recipient])) for recipient in sorted(mapping)]
        for recipient,subject,body in reports:
            deliver(args,day,subject,body,(recipient,),recipient_message_id(day,recipient))
        return
    subject,body=build_report(pool,day,format_test=args.format_test,personalize=args.personalize,diagnostic=args.diagnostic)
    if args.diagnostic: subject="[DIAGNOSTIC TEST] "+subject
    if args.personalize: subject+=" — Formatting Audit Preview"
    if args.test and not args.format_test: subject="[TEST] "+subject
    if args.preview: args.preview.write_text(body,encoding="utf-8")
    if not (args.send or args.draft): return
    if not args.format_test or not SENDER:
        raise ValueError("Sender-only format test required")
    deliver(args,day,subject,body,(SENDER,),make_msgid(domain="gmail.com"))


def deliver(args,day,subject,body,recipients,mid):
    password=os.environ["GMAIL_APP_PASSWORD"]
    now = dt.datetime.now(TZ)
    if args.delivery_day and now.date() != day:
        raise RuntimeError("Toronto report date changed during the run")
    if not (args.draft or args.test or args.format_test or args.report_date) and now.time() < dt.time(7, 30):
        raise RuntimeError("Production delivery starts at 7:30 a.m. Toronto time")
    if not (args.test or args.format_test) and sent_message_exists(password, mid):
        print("Report already sent; skipping")
        return
    msg=EmailMessage()
    msg["From"]=SENDER; msg["To"]=", ".join(recipients); msg["Subject"]=subject; msg["Message-ID"]=mid
    msg["Reply-To"]=SENDER
    msg.set_content(
        "View the HTML report in your email client.\n\n"
        "Explore the new Batspool2027 dashboard: "+DASHBOARD+"\n"
        "Detailed analysis, interactive charts, tables and visuals beyond the official standings.\n"
        "Official pool standings on PickupHockey: "+POOL_URL+"\n\n"
        "Unsubscribe from these reports: https://tally.so/r/kbyEJr"
    )
    msg.add_alternative(body,subtype="html")
    html_part=msg.get_payload()[-1]
    for team in sorted(set(re.findall(r"cid:([A-Z]{2,4})_trimmed\.png",body))):
        data=(Path("logo-preview") / f"{team}.png").read_bytes()
        html_part.add_related(data,maintype="image",subtype="png",cid=f"<{team}_trimmed.png>",disposition="inline")
    if args.draft:
        if args.test or args.format_test: raise ValueError("Draft mode requires production report")
        with imaplib.IMAP4_SSL("imap.gmail.com",timeout=30) as imap:
            imap.login(SENDER,password)
            status,_=imap.select('"[Gmail]/Drafts"',readonly=True)
            if status!="OK": raise RuntimeError("Cannot inspect drafts")
            status,data=imap.search(None,"HEADER","Message-ID",mid)
            if status!="OK": raise RuntimeError("Cannot verify prior draft")
            if data[0]:
                print("Report draft already exists; skipping")
                return
            status,_=imap.append('"[Gmail]/Drafts"',r"\Draft",None,msg.as_bytes())
            if status!="OK": raise RuntimeError("Draft creation failed")
        print("Report draft created")
        return
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com",465,context=ssl.create_default_context(),timeout=30) as smtp:
            smtp.login(SENDER,password)
            refused=smtp.send_message(msg,to_addrs=recipients)
    except OSError as error:
        raise RuntimeError(f"Gmail SMTP send returned {type(error).__name__}; check Sent before retrying") from None
        if refused: raise RuntimeError("One or more recipients rejected")
    print("Email accepted by Gmail SMTP")
    for delay in (0, 2, 5, 10):
        if delay:
            time.sleep(delay)
        if sent_message_exists(password, mid):
            print("Email confirmed in Gmail Sent")
            return
    raise RuntimeError("Gmail accepted the message but it is not yet visible in Sent")

if __name__=="__main__":
    main()
