/** Validate a protected dashboard build without publishing or printing its contents. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { scoreSeason } from "./scoring.mjs";
import { incomingPlayerChoices, undraftedPlayerRows, makeComparison, verifyDashboardBaseline } from "./what_if.mjs";

try {
  const folder = process.argv[2];
  const html = readFileSync(join(folder, "index.html"), "utf8");
  const pool = JSON.parse(html.match(/^const POOL = (.+);$/m)[1]);
  const payload = JSON.parse(readFileSync(join(folder, "what-if", "scoring.json"), "utf8"));
  assert.ok(pool.whatIf && !pool.demo && !pool.rosterState && !pool.leagueScoring);
  assert.ok(payload.scoring.days.every(day => !Object.hasOwn(day, "profiles")));
  assert.match(readFileSync(join(folder, "_headers"), "utf8"), /Cache-Control: private, no-store/);

  const actual = scoreSeason(payload.scoring, payload.rosters);
  verifyDashboardBaseline(pool, payload, actual);
  const contestants = actual.officialRosters;
  const owned = new Set(contestants.flatMap(({ slots }) => slots.map(slot => slot.playerId)));
  const incoming = Object.keys(payload.catalogue).map(Number).find(id => !owned.has(id));
  assert.ok(incoming, "No free player in the validated catalogue");
  const choices = incomingPlayerChoices(payload, pool.playerBoard.start);
  assert.equal(choices.length, Object.keys(payload.catalogue).length);
  assert.ok(choices.every((entry, i) => i === 0 || choices[i-1].nhl.points >= entry.nhl.points));
  const free = undraftedPlayerRows(payload, pool.playerBoard);
  assert.deepEqual(new Set(free.map(row => row.id)), new Set(choices.filter(entry => !owned.has(entry.id)).map(entry => entry.id)));
  const hypothetical = makeComparison(pool, payload, [{
    // A cutoff-date change exercises the private build while preserving all
    // earlier dates and avoiding assumptions about official future versions.
    date: pool.end, contestantId: contestants[0].id,
    removePlayerId: contestants[0].slots[0].playerId, addPlayerId: incoming,
  }], actual);
  const board = hypothetical.pool.playerBoard.rows;
  assert.ok(!undraftedPlayerRows(payload, hypothetical.pool.playerBoard).some(row => row.id === incoming));
  const added = board.find(row => row.owner === hypothetical.pool.contestants[0].name && row.id === incoming);
  const nhlLines = payload.scoring.days.flatMap(({ games }) => games.flatMap(([, players]) =>
    players.filter(([id, , , , played]) => id === incoming && played)));
  assert.equal(added.nhl.games, nhlLines.length);
  assert.equal(added.nhl.goals, nhlLines.reduce((sum, line) => sum + line[2], 0));
  assert.equal(added.nhl.assists, nhlLines.reduce((sum, line) => sum + line[3], 0));
  assert.equal(added.total, added.nhl.night ?? 0);
  for (const contestant of hypothetical.pool.contestants) {
    const rows = board.filter(row => row.owner === contestant.name);
    assert.equal(rows.reduce((sum, row) => sum + row.total, 0), contestant.actualPoints);
    assert.equal(rows.filter(row => row.current).length, 12);
  }
  console.log(`Protected What If build verified for ${actual.days.length} dates and ${contestants.length} rosters.`);
  console.log("Confirmed NHL season totals and cutoff-date pool credit use separate scoring windows.");
} catch (error) {
  console.error(`Protected What If validation failed (${error.name}).`);
  process.exitCode = 1;
}
