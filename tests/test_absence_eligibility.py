import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from absence_history import eligible_team, episodes

class EligibilityTests(unittest.TestCase):
    def test_verified_override(self):
        ledger={"1":[{"from":"2026-11-01","through":"2026-11-30","team":"TOR","eligible":False}]}
        self.assertFalse(eligible_team(ledger,1,"2026-11-20","TOR",{"team":"TOR","activeRoster":True},{1:{"team":"TOR","activeRoster":True}},{"end":"2026-11-19"},"2026-11-20",{}))
        ledger["1"][0]["eligible"]=True
        self.assertTrue(eligible_team(ledger,1,"2026-11-20","TOR",{}, {},{},"2026-12-01",{}))
        self.assertFalse(eligible_team(ledger,1,"2026-11-20","MTL",{}, {},{},"2026-12-01",{}))
    def test_adjacent_snapshots(self):
        row={"team":"TOR","activeRoster":True}
        old={1:dict(row)}
        args=({},1,"2026-11-20","TOR",row,old,{"end":"2026-11-19"},"2026-11-20",{})
        self.assertTrue(eligible_team(*args))
        old[1]["activeRoster"]=False
        self.assertFalse(eligible_team(*args))
    def test_two_game_return(self):
        records=[dict(date=d,gameId=i,code="IR",reason="knee",icon="🩼") for i,d in enumerate(["2026-11-01","2026-11-05"])]
        self.assertEqual(episodes(records,{"2026-11-02","2026-11-03"})[0]["games"],2)
        self.assertEqual(len(episodes(records,{"2026-11-02","2026-11-03","2026-11-04"})),2)

    def test_unknown_range(self):
        records=[dict(date=d,gameId=i,code="UNK",reason="UNK",icon="🪑") for i,d in enumerate(["2026-11-01","2026-11-05"])]
        result=episodes(records,set())
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["games"],2)
        self.assertEqual(result[0]["lastDate"],"2026-11-05")
    def test_report_parser(self):
        from absence_history import parse_report
        rows=[dict(id=1,name="Zach Hyman"),dict(id=2,name="Connor Bedard")]
        result=parse_report(["Injured: Zach Hyman (upper body), Connor Bedard (shoulder surgery)"],rows)
        self.assertEqual(result[1],("🩼","INJ","upper body"))
        self.assertEqual(result[2][0],"🩼")
