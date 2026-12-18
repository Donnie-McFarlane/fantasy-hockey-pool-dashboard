"""Regression tests for shared Wednesday/Friday/Sunday email formatting."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import weekly_report as wr


def player(points, goals=0, name="Example", season=0):
    return dict(points=points, goals=goals, name=name, season=season,
                team="TOR", round=1, owner="Contestant")


def group(*tiers):
    return [player(value, name=f"Player {i}") for i, value
            in enumerate((pts for score, count in tiers for pts in [score] * count))]


class PickRules(unittest.TestCase):
    def check(self, tiers, expected):
        data = group(*tiers)
        selected = wr.top_picks(data)
        self.assertEqual([p["points"] for p in selected], expected)
        self.assertLessEqual(len(selected), 5)

    def test_noninjury_absence_labels(self):
        for raw, suffix in (("Suspended","🪑 SUSP"),("Healthy Scratch","🪑 HS"),("Rest Day","🪑 REST"),("Personal Reasons","🪑 PERS"),("Leave of Absence","🪑 LOA"),("Non-Injury Related","🪑"),("Injured Reserve","🩼 IR"),("Unknown","🩼"),(True,"🩼")):
            self.assertEqual(wr.season_player_label("Example", [], "2026-12-03", raw), "Example (0-0) "+suffix)
        self.assertEqual(wr.season_player_label("Example", [], "2026-12-03", False), "Example (0-0)")

    def test_blowout_vocabulary_and_injury_status(self):
        ordinary = {"routed","crushed","dominated","trounced","overwhelmed","cruised past","blew out"}
        extreme = {"annihilated","demolished","humbled","steamrolled"}
        for margin in (5,6):
            self.assertEqual({wr.blowout_verb(margin,i) for i in range(28)}, ordinary)
        for margin in (7,8,10):
            self.assertEqual({wr.blowout_verb(margin,i) for i in range(28)}, extreme)
        for raw, expected in (("Day-To-Day","DTD"),("Injured Reserve","IR"),("Long-Term Injured Reserve","LTIR"),("IR Non-Roster","IR-NR"),("Out","OUT"),("unknown","")):
            self.assertEqual(wr.compact_injury_status(raw),expected)

    def test_upcoming_matchup_layout(self):
        games = [{"awayTeam":{"abbrev":"MTL"}, "homeTeam":{"abbrev":"TOR"}}]
        out = wr.render_upcoming(games, {"MTL":(18,"29th","0-3-2")}, {"MTL":["Example (2-4) 🩼 DTD"]})
        self.assertLess(out.index("MTL_trimmed.png"), out.index("TOR_trimmed.png"))
        self.assertIn("29th", out)
        self.assertIn("🩼 DTD", out)
        self.assertIn("N/A", out)
        self.assertEqual(out.count('valign="top"'), 2)
        self.assertIn("No NHL games scheduled.", wr.render_upcoming([], {}, {}))
        self.assertEqual(wr.season_player_label("Example", [], "2026-11-26", "LTIR"), "Example (0-0) 🩼 LTIR")

    def test_no_points(self):
        self.check([], [])
        self.check([(0, 11)], [])

    def test_top_tier_three_plus_only(self):
        self.check([(8, 3), (7, 2), (6, 1)], [8, 8, 8])
        self.check([(8, 7), (7, 1)], [8] * 5)

    def test_top_plus_second_tier(self):
        self.check([(8, 1), (6, 3), (5, 1)], [8, 6, 6, 6])
        self.check([(8, 1), (6, 7)], [8, 6, 6, 6, 6])

    def test_third_tier_and_limit(self):
        self.check([(9, 1), (8, 1), (7, 3)], [9, 8, 7, 7, 7])
        self.check([(9, 1), (8, 1), (7, 4)], [9, 8])
        self.check([(9, 2), (8, 1), (7, 2)], [9, 9, 8, 7, 7])
        self.check([(9, 2), (8, 1), (7, 3)], [9, 9, 8])
        self.check([(9, 2), (8, 2), (7, 1)], [9, 9, 8, 8, 7])

    def test_half_of_top_cutoff(self):
        self.check([(10, 1), (5, 2), (4, 3)], [10, 5, 5])
        self.check([(9, 1), (4, 8)], [9])
        self.check([(1, 2)], [1, 1])

    def test_tie_breaker(self):
        data=[player(5, goals=1, name="X"),player(5, goals=3, name="Y"),
              player(5, goals=2, name="Z")]
        self.assertEqual([x["name"] for x in wr.top_picks(data)], ["Y","Z","X"])


class DisplayRules(unittest.TestCase):
    def test_compact_statistics_do_not_wrap(self):
        sample=wr.stat_text("Cutter Gauthier (23-9)*; 3-1-1; (+2); 12***; 4 pts; (2026-11-27)")
        for token in ("(23-9)*","3-1-1","(+2)","12***","4&nbsp;pts","(2026-11-27)"):
            self.assertIn('<span style="white-space:nowrap">'+token+'</span>',sample)
        self.assertTrue(sample.startswith("Cutter Gauthier "))
        self.assertIn("&lt;unsafe&gt;",wr.stat_text("<unsafe>"))
        self.assertIn('white-space:nowrap">3-1-1</span>',wr.table(["Last 5"],[["3-1-1"]]))

    def test_ordinals(self):
        self.assertEqual(wr.ordinal(1), "1st")
        self.assertEqual(wr.ordinal(2), "2nd")
        self.assertEqual(wr.ordinal(3), "3rd")
        self.assertEqual(wr.ordinal(11), "11th")
        self.assertEqual(wr.ordinal(12), "12th")
        self.assertEqual(wr.ordinal(13), "13th")
        self.assertEqual(wr.ordinal(21), "21st")
        self.assertEqual(wr.ordinal(22), "22nd")
        self.assertEqual(wr.ordinal(23), "23rd")
        self.assertEqual(wr.ordinal(32), "32nd")
        self.assertEqual(wr.ordinal(None), "N/A")

    def test_blank_compact_header(self):
        txt=wr.table(["Matchup","PTS","LG","L5"],[[wr.Markup(wr.logo("MTL")+"MTL @"),42,"2nd","3-1-1"]],
                     compact_header=True)
        self.assertNotIn(">Matchup<",txt)
        self.assertNotIn(">PTS<",txt)
        self.assertIn("height:7px",txt)
        self.assertIn("MTL_trimmed.png",txt)
        self.assertIn("MTL @",txt)
        self.assertIn("color:#000",txt)

    def test_first_matchup_has_true_header(self):
        txt=wr.table(["Matchup","PTS","LG","L5"],[["TOR",30,"1st","4-0-1"]])
        self.assertIn(">Matchup<",txt)
        self.assertIn(">LG<",txt)
        self.assertNotIn("height:7px",txt)

    def test_bad_logo_token_ignored(self):
        self.assertEqual(wr.logo('<bad>'), "")
        self.assertIn('alt="TOR logo"',wr.logo("TOR"))

    def test_no_scorers_omits_top_picks(self):
        from datetime import date
        empty={"first":date(2026,11,25),"last":date(2026,11,26),
               "players":[player(0)],"delta":{"A":0},"moves":{"A":0},
               "rb":{"A":1},"ra":{"A":1},"pd":[]}
        txt=wr.render_period(empty)
        self.assertNotIn("Top 0 Picks",txt)
        self.assertNotIn("Top 3 Picks",txt)
        self.assertNotIn("Top 1 Picks",txt)

    def test_picks_count_and_logo_in_period(self):
        from datetime import date
        data={"first":date(2026,11,25),"last":date(2026,11,26),
              "players":[player(6,name="A"),player(4,name="B"),
                         player(3,name="C"),player(0,name="D")],
              "delta":{"A":13},"moves":{"A":0},
              "rb":{"A":1},"ra":{"A":1},"pd":[]}
        txt=wr.render_period(data)
        self.assertIn("Top 3 Picks",txt)
        self.assertIn("TOR_trimmed.png",txt)
        self.assertNotIn("D (TOR)",txt)

    def test_sunday_player_highlight_has_logo(self):
        data=[(5,"Sample Player","Contestant","2026-11-27")]
        txt=wr.peak_players_html(data,{"Sample Player":"MTL"})
        self.assertIn("MTL_trimmed.png",txt)
        self.assertIn('Sample <span style="white-space:nowrap">Player&nbsp;<img',txt)

    def test_home_away_scoreboard_is_centered_and_headerless(self):
        games=[{"awayTeam":{"abbrev":"TOR","score":2},
                "homeTeam":{"abbrev":"MTL","score":4},
                "gameOutcome":{"lastPeriodType":"REG"}},
               {"awayTeam":{"abbrev":"BOS","score":3},
                "homeTeam":{"abbrev":"NYR","score":2},
                "gameOutcome":{"lastPeriodType":"OT"}},
               {"awayTeam":{"abbrev":"LAK","score":1},
                "homeTeam":{"abbrev":"SJS","score":2},
                "gameOutcome":{"lastPeriodType":"SO"}}]
        output=wr.render_results(games)
        self.assertNotIn("<th", output)
        self.assertNotIn("Winner", output)
        self.assertNotIn("Loser", output)
        self.assertNotIn("REG", output)
        self.assertIn(">OT</span>", output)
        self.assertIn(">SO</span>", output)
        self.assertIn("MTL_trimmed.png", output)
        self.assertIn('width="15" height="15"', output)
        self.assertIn("text-align:right", output)
        self.assertIn("text-align:left", output)
        self.assertIn("text-align:center", output)
        self.assertIn('width:22px;text-align:right', output)
        self.assertIn('width:12px;text-align:center', output)
        self.assertIn('width:22px;text-align:left', output)
        self.assertIn("<strong>4</strong>", output)
        self.assertIn("<strong>3</strong>", output)
        self.assertIn("<strong>2</strong>", output)
        self.assertNotIn(" (Home)", output)
        self.assertNotIn(" (Away)", output)
        # Home appears before Away, independently of who won.
        self.assertLess(output.index("MTL_trimmed.png"),output.index("TOR_trimmed.png"))
        self.assertLess(output.index("NYR_trimmed.png"),output.index("BOS_trimmed.png"))

    def test_tied_zero_score_does_not_invent_winner(self):
        game={"homeTeam":{"abbrev":"NYR","score":0},
              "awayTeam":{"abbrev":"BOS","score":0},
              "gameOutcome":{"lastPeriodType":"SO"}}
        output=wr.render_results([game])
        self.assertNotIn("<strong>0</strong>",output)
        self.assertIn(">SO</span>",output)

    def test_upcoming_season_player_totals(self):
        games=[{"gameDate":"2026-11-25","goals":2,"assists":3},{"gameDate":"2026-11-26","goals":0,"assists":1},{"gameDate":"2026-11-27","goals":4,"assists":2}]
        self.assertEqual(wr.season_player_label("Example",games,"2026-11-26"),"Example (2-4)")
        self.assertEqual(wr.season_player_label("Example",games,"2026-11-26",True),"Example (2-4) 🩼")
        self.assertEqual(wr.season_player_label("Example",[],"2026-11-26"),"Example (0-0)")

    def test_personalized_completed_games(self):
        players=[{"playerId":1,"name":"Example One"},{"playerId":2,"name":"Example Two"},{"playerId":3,"name":"Absent"}]
        logs={1:[{"gameId":101,"teamAbbrev":"MTL","goals":0,"assists":0}],2:[{"gameId":101,"teamAbbrev":"TOR","goals":1,"assists":2},{"gameId":102,"teamAbbrev":"TOR","goals":0,"assists":1}],3:[]}
        labels=wr.completed_player_labels(players,logs)
        game={"id":101,"homeTeam":{"abbrev":"MTL","score":4},"awayTeam":{"abbrev":"TOR","score":3}}
        output=wr.render_results([game],labels)
        self.assertIn('<strong>Example One</strong> <span style="white-space:nowrap">(0-0)</span>',output)
        self.assertIn('<strong>Example Two</strong> <span style="white-space:nowrap">(1-2)</span>',output)
        self.assertNotIn('<strong>Example Two</strong> <span style="white-space:nowrap">(0-1)</span>',output)
        self.assertNotIn("Absent",output)
        self.assertLess(output.index("MTL_trimmed.png"),output.index('<strong>Example One</strong> <span style="white-space:nowrap">(0-0)</span>'))
        self.assertLess(output.index("TOR_trimmed.png"),output.index('<strong>Example Two</strong> <span style="white-space:nowrap">(1-2)</span>'))
        self.assertNotIn("Example One",wr.render_results([game]))

    def test_empty_scoreboard(self):
        self.assertIn("No NHL games played.",wr.render_results([]))

    def test_missing_result_scores_rejected(self):
        game={"awayTeam":{"abbrev":"TOR"},
              "homeTeam":{"abbrev":"MTL","score":2}}
        with self.assertRaises(ValueError):
            wr.render_results([game])

    def test_schedule_blue_bands_and_asterisks(self):
        rows = [
            ["A", (1,1), (4,2), (5,3)],
            ["B", (7,0), (10,1), (17,1)],
            ["C", (5,0), (8,0), (13,0)],
        ]
        markup = wr.scheduled_games_table(["Contestant","Fri","Sat","Total"],rows)
        for color in ("#dfedf9","#a6c8eb","#5e97cb"):
            self.assertIn(f"background:{color}",markup)
        self.assertNotIn("#f1a1a6",markup)
        self.assertIn('white-space:nowrap">1*</span></td>',markup)
        self.assertIn('white-space:nowrap">4**</span></td>',markup)
        self.assertIn('white-space:nowrap">5***</span></td>',markup)
        self.assertIn('white-space:nowrap">17*</span></td>',markup)
        self.assertNotIn("(3)",markup)
        self.assertIn('width:30.00%',markup)
        self.assertIn('width:25.00%',markup)
        self.assertIn('width:20.00%',markup)
        self.assertIn('background:#ffffff',markup)
        self.assertIn('background:#afb5be',markup)
        # Six daily cells, one shared range. No daily white cells.
        self.assertNotIn('background:#ffffff;color:#000;text-align:center">1',markup)

    def test_total_scale_stays_separate(self):
        rows=[["A",(1,0),(2,0),(3,0)],["B",(9,0),(10,0),(19,0)]]
        result=wr.scheduled_games_table(["Contestant","Fri","Sat","Total"],rows)
        self.assertIn('background:#ffffff',result)
        self.assertIn('background:#afb5be',result)
        self.assertIn('background:#dfedf9',result)
        self.assertIn('background:#5e97cb',result)

    def test_uniform_and_empty_schedule(self):
        self.assertIn("</table>",wr.scheduled_games_table(["Contestant","Fri","Total"],[]))
        markup=wr.scheduled_games_table(["Contestant","Fri","Total"],[["A",(0,0),(0,0)]])
        self.assertIn('background:#a6c8eb',markup)
        self.assertNotIn("#f1a1a6",markup)
        self.assertIn('background:#ffffff',markup)

    def test_upcoming_column_alignment(self):
        out=wr.table(["Matchup","Pts","Rank","Last 5"],[["TOR",21,"27th","1-3-1"]])
        self.assertIn('text-align:left;color:#29475c;font-size:15px;font-weight:700">Matchup',out)
        for header in ("Pts","Rank","Last 5"):
            self.assertIn('text-align:center;color:#29475c;font-size:15px;font-weight:700">'+header,out)
        self.assertIn('color:#000;text-align:left">TOR',out)
        self.assertIn('color:#000;text-align:center"><strong>21</strong>',out)
        self.assertIn('color:#000;text-align:center">27th',out)
        self.assertIn('color:#000;text-align:center"><span style="white-space:nowrap">1-3-1',out)

    def test_upcoming_header_widths_and_labels(self):
        out=wr.table(["Matchup","Pts","Rank","Last 5"],
                     [[wr.Markup(wr.logo("MTL")+"MTL @"),42,"3rd","3-1-1"]])
        self.assertIn("width:36%",out)
        self.assertIn("width:15%",out)
        self.assertIn("width:19%",out)
        self.assertIn("width:30%",out)
        self.assertIn(">Pts<",out)
        self.assertIn(">Rank<",out)
        self.assertIn(">Last 5<",out)


    def test_heading_centering(self):
        self.assertIn('text-align:center',wr.section("Around the NHL"))
        self.assertIn('text-align:center',wr.field("Top Contestant", "A"))
        self.assertIn("font-weight:700",wr.subheading("Top Contestant"))
        self.assertIn("border-top:1px",wr.section("Around the NHL"))

    def test_three_discrete_blue_shades(self):
        # Values across day columns share one set of 3 bins.
        rows = [
            ["A", (0, 0), (4, 0), (4, 0)],
            ["B", (8, 0), (12, 0), (20, 0)],
        ]
        result = wr.scheduled_games_table(["Contestant","Fri","Sat","Total"], rows)
        self.assertIn("background:#dfedf9", result)
        self.assertIn("background:#a6c8eb", result)
        self.assertIn("background:#5e97cb", result)
        self.assertNotIn("#f1a1a6", result)
        self.assertIn("background:#ffffff", result)  # Total's minimum alone

    def test_post_intro_centering_preserves_table_alignment(self):
        self.assertIn("text-align:center", wr.subheading("Scheduled Player Games"))
        self.assertIn("text-align:left", wr.table(["Name"], [["Example"]]))
        self.assertIn('text-align:center', wr.section("Looking Ahead"))

    def test_all_data_table_alignment(self):
        for headers,row in [
            (["Player","Pts","Round","Contestant"],["Long Player Name",4,1,"Name"]),
            (["Contestant","Pts"],["Name",4]),
            (["Rank","Contestant","Pts","Week","+/-","Behind lead","Behind money"],[1,"Name",123,12,"+2",0,0]),
        ]:
            output=wr.table(headers,[row])
            display=(["#","Name","Pts","Wk","+/−","−1st","−3rd"] if len(headers)==7 else ["Player","Pts","Rnd","Name"] if len(headers)==4 else headers)
            size=15
            for header,label in zip(headers,display):
                align="left" if len(headers)!=2 and header in ("Player","Contestant") else "center"
                self.assertIn('text-align:'+align+f';color:#29475c;font-size:{size}px;font-weight:700">'+label,output)
            self.assertEqual(output.count("white-space:nowrap;word-break:normal"),len(headers))
            self.assertIn('color:#000;text-align:'+("center" if len(headers)==2 else "left")+'">Name',output)
        self.assertIn('text-align:center;color:#29475c;font-size:15px;font-weight:700">Name',wr.scheduled_games_table(["Contestant","Sun","Mon","Tue","Total"],[["Name",(1,0),(2,1),(3,0),(6,1)]]))

    def test_logo_only_picks(self):
        label=wr.player_label("Example Player","TOR")
        self.assertIn("TOR_trimmed.png",label)
        self.assertIn('Example <span style="white-space:nowrap">Player&nbsp;<img',label)
        self.assertNotIn("(TOR)",label)

    def test_complete_edition_rendering(self):
        from datetime import date
        import json
        from pathlib import Path
        # Use synthetic fixtures rather than live network calls or private data.
        names=[f"Contestant {i}" for i in range(11)]
        roster=[{"name":n,"players":[{"name":f"Player {i*12+j}","playerId":i*12+j+1} for j in range(12)]} for i,n in enumerate(names)]
        draft={str(i+1):[i%12+1,"Player","TOR"] for i in range(132)}
        for day in (date(2026,11,25),date(2026,11,27),date(2026,11,29)):
            first,last,future=wr.windows(day)
            history=[dict(date=str(d),**{n:0 for n in names}) for d in wr.dates(day-8*wr.DAY,last)]
            pool={"end":str(last),"contestants":roster,"history":history,"playerBoard":{"rows":[]}}
            for personalize in (None,names[0]):
                with patch.object(Path,"read_text",return_value=json.dumps(draft)), patch.object(wr,"game_log",side_effect=lambda p:(p["playerId"],[])), patch.object(wr,"score_day",return_value=[]):
                    subject,body=wr.build_report(pool,day,format_test=True,personalize=personalize)
                self.assertEqual(subject,wr.SUBJECTS[day.weekday()]+" | Batspool2027")
                for title in ("Around the NHL","Looking Ahead","Scheduled Player Games","Upcoming NHL Games","No NHL games played.","No NHL games scheduled.","N/A"):
                    self.assertIn(title,body)
                self.assertEqual(body.count("<table"),body.count("</table>"))
                self.assertEqual(body.count("<tr>"),body.count("</tr>"))
                self.assertTrue(body.endswith("</body></html>"))
                self.assertEqual("Week in Review" in body,day.weekday()==6)
                self.assertEqual("Current Standings" in body,day.weekday()==6)
                self.assertEqual("Season stats:" in body,bool(personalize))
                self.assertNotIn("Top 0 Picks",body)

    def test_report_versions_are_shared(self):
        self.assertEqual(wr.SUBJECTS[2], "The SMT Report")
        self.assertEqual(wr.SUBJECTS[4], "The Friday Check-Up")
        self.assertEqual(wr.SUBJECTS[6], "The Sunday Review")
        from datetime import date
        self.assertEqual(wr.windows(date(2026,11,27))[0],date(2026,11,25))



class RecipientSubscriptions(unittest.TestCase):
    def test_subset_and_expansion(self):
        addresses = {f"user{i}@example.invalid": f"Contestant {i}" for i in range(11)}
        names = set(addresses.values())
        for count in (1, 2, 5, 10, 11):
            active = tuple(list(addresses)[-count:])
            self.assertEqual(wr.subscribed_recipients(addresses, active, names),
                             {a: addresses[a] for a in active})

    def test_unused_entries_do_not_block_delivery(self):
        self.assertEqual(wr.subscribed_recipients(
            {"a@example.invalid": "A", "b@example.invalid": "Unverified"},
            ("a@example.invalid",), {"A"}), {"a@example.invalid": "A"})

    def test_invalid_active_subscriptions(self):
        mapping = {"a@example.invalid": "A", "b@example.invalid": "A",
                   "c@example.invalid": "Unknown"}
        for active in ((), ("missing@example.invalid",),
                       ("a@example.invalid", "a@example.invalid"),
                       ("a@example.invalid", "b@example.invalid"),
                       ("c@example.invalid",)):
            with self.subTest(active=active), self.assertRaises(ValueError):
                wr.subscribed_recipients(mapping, active, {"A"})
        with self.assertRaises(ValueError):
            wr.subscribed_recipients([], ("a@example.invalid",), {"A"})

    def test_message_id_stable_and_private(self):
        with patch.dict(os.environ, {"LIVE_STATE_KEY": "synthetic-test-key"}):
            first = wr.recipient_message_id("2026-12-02", "a@example.invalid")
            self.assertEqual(first, wr.recipient_message_id("2026-12-02", "a@example.invalid"))
            self.assertNotEqual(first, wr.recipient_message_id("2026-12-02", "b@example.invalid"))
            self.assertNotEqual(first, wr.recipient_message_id("2026-12-04", "a@example.invalid"))
            self.assertNotIn("a@example.invalid", first)


class ProductionDelivery(unittest.TestCase):
    day = wr.dt.date(2026, 12, 11)
    recipients = {"a@example.invalid": "A", "b@example.invalid": "B"}

    @patch.dict(os.environ, {"GMAIL_APP_PASSWORD": "test", "LIVE_STATE_KEY": "test"})
    def test_retry_renders_and_sends_only_missing_recipient(self):
        with patch.object(wr, "sent_message_exists", side_effect=[True, False]), \
                patch.object(wr, "build_report", return_value=("Report", "<p>Test</p>")) as render, \
                patch.object(wr, "deliver") as deliver:
            wr.send_production_reports(None, {}, self.day, self.recipients)
        render.assert_called_once_with({}, self.day, personalize="B")
        deliver.assert_called_once_with(None, self.day, "Report", "<p>Test</p>",
                                        ("b@example.invalid",),
                                        wr.recipient_message_id(self.day, "b@example.invalid"))

    @patch.dict(os.environ, {"GMAIL_APP_PASSWORD": "test", "LIVE_STATE_KEY": "test"})
    def test_delivery_failure_does_not_block_other_recipients(self):
        with patch.object(wr, "sent_message_exists", return_value=False), \
                patch.object(wr, "build_report", return_value=("Report", "<p>Test</p>")), \
                patch.object(wr, "deliver", side_effect=[RuntimeError("Temporary failure"), None]) as deliver:
            with self.assertRaisesRegex(RuntimeError, "Delivery incomplete"):
                wr.send_production_reports(None, {}, self.day, self.recipients)
        self.assertEqual(deliver.call_count, 2)

    @patch.dict(os.environ, {"GMAIL_APP_PASSWORD": "test", "LIVE_STATE_KEY": "test",
                             "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"})
    def test_partial_delivery_status_contains_only_aggregate_evidence(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            args = SimpleNamespace(delivery_status=path)
            with patch.object(wr, "sent_message_exists", side_effect=[True, False]), \
                    patch.object(wr, "build_report", return_value=("Report", "<p>Test</p>")), \
                    patch.object(wr, "deliver", side_effect=RuntimeError("Temporary failure")):
                with self.assertRaisesRegex(RuntimeError, "Delivery incomplete"):
                    wr.send_production_reports(args, {"end": "2026-12-10"}, self.day, self.recipients)
            raw = path.read_text()
        status = json.loads(raw)
        self.assertEqual((status["expected"], status["confirmed"], status["sent_this_attempt"]), (2, 1, 0))
        self.assertEqual((status["run_id"], status["run_attempt"]), ("123", "2"))
        self.assertNotIn("@example.invalid", raw)

    @patch.dict(os.environ, {"GMAIL_APP_PASSWORD": "test"})
    def test_late_send_and_sent_confirmation(self):
        args = SimpleNamespace(delivery_day=self.day, draft=False, test=False,
                               format_test=False, report_date=None)
        late = wr.dt.datetime(2026, 12, 11, 10, 15, tzinfo=wr.TZ)
        with patch.object(wr.dt, "datetime", wraps=wr.dt.datetime) as clock, \
                patch.object(wr, "sent_message_exists", side_effect=[False, False, True]), \
                patch.object(wr.smtplib, "SMTP_SSL") as smtp, \
                patch.object(wr.time, "sleep") as sleep:
            clock.now.return_value = late
            connection = smtp.return_value.__enter__.return_value
            connection.send_message.return_value = {}
            wr.deliver(args, self.day, "Report", "<p>Test</p>", ("a@example.invalid",), "<test@example.invalid>")
        connection.send_message.assert_called_once()
        sleep.assert_called_once_with(2)

    def test_early_and_stale_runs_do_not_send(self):
        early = wr.dt.datetime(2026, 12, 11, 7, 29, tzinfo=wr.TZ)
        late = wr.dt.datetime(2026, 12, 11, 9, 15, tzinfo=wr.TZ)
        argv = ["weekly_report.py", "--checkpoint", "scores.json", "--send",
                "--delivery-day", self.day.isoformat()]
        with patch("sys.argv", argv), patch.object(wr.dt, "datetime", wraps=wr.dt.datetime) as clock, \
                patch.object(wr.Path, "read_text", return_value='{"end": "2026-12-09"}') as read, \
                patch.object(wr, "relabel", side_effect=lambda pool, names: pool), \
                patch.object(wr, "live_names", return_value=[]), \
                patch.object(wr, "send_production_reports") as send:
            clock.now.return_value = early
            wr.main()
            read.assert_not_called()
            clock.now.return_value = late
            wr.main()
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
