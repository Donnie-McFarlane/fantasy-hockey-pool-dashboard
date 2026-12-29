import test from "node:test";
import assert from "node:assert/strict";
import { incomingPlayerChoices, undraftedPlayerRows, rosterBeforeSubstitution } from "../scripts/what_if.mjs";

const start = "2026-09-29", through = "2026-10-01";
const profile = (name, extra = {}) => ({ name, position: "C", lastBoxscoreTeam: "TOR", ...extra });
const payload = {
  scoring: { schemaVersion: 1, start, through, days: [
    { date: start, games: [[1, [[1,"TOR",0,1,1], [20,"TOR",1,1,1], [21,"TOR",2,0,1], [22,"TOR",0,0,0]]]] },
    { date: "2026-09-30", games: [] },
    { date: through, games: [[2, [[20,"TOR",0,0,1], [23,"TOR",0,0,1]]]] },
  ] },
  catalogue: { 1: profile("Rostered"), 20: profile("Zulu"), 21: profile("Alpha", {currentTeam:"MTL", tonight:true, injury:""}), 22:profile("No appearance"), 23:profile("Zero points"), 24:profile("Never played") },
  rosters: { schemaVersion: 1, originalDraft: [{id:"pool-01", slots:Array.from({length:12}, (_,i)=>({slot:i+1,draftRound:i+1,playerId:i+1}))}], amendments: [] },
};

test("Incoming choices sort by full season NHL points, ties by name and ID", () => {
  const choices = incomingPlayerChoices(payload, through);
  assert.deepEqual(choices.map(({id})=>id), [21,20,1,24,22,23]);
  assert.deepEqual(choices[1].nhl, {goals:1,assists:1,games:2,points:2,night:0,week:0});
  assert.deepEqual(choices[4].nhl, {goals:0,assists:0,games:0,points:0,night:null,week:null});
});

test("Undrafted rows exclude only current roster identities and use NHL statistics", () => {
  const playerBoard = {start, rows:[{id:1,current:true},{id:20,current:false},{id:21,current:true},{id:22,officialOnly:true,current:false}]};
  const rows = undraftedPlayerRows(payload,playerBoard);
  assert.deepEqual(rows.map(({id})=>id),[20,24,22,23]);
  assert.deepEqual(rows[0].nhl, {goals:1,assists:1,games:2,points:2,night:0,week:2});
  assert.equal(rows[0].total,2);
  assert.equal(rows[0].owner,null);
  assert.equal(rows[0].round,null);
  assert.equal(rows[0].injury,null);
  assert.equal(rows[0].tonight,null);
  assert.equal(rows.at(-1).night,0);
});

test("Effective date availability includes previous scenario edits, not simultaneous trades", () => {
  const edits = [{date:start,contestantId:"pool-01",removePlayerId:1,addPlayerId:20}];
  const before = rosterBeforeSubstitution(payload,edits,start)[0].slots.map(({playerId})=>playerId);
  const after = rosterBeforeSubstitution(payload,edits,through)[0].slots.map(({playerId})=>playerId);
  assert.ok(before.includes(1) && !before.includes(20));
  assert.ok(after.includes(20) && !after.includes(1));
});
