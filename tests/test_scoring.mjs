import assert from "node:assert/strict";
import test from "node:test";
import { scoreRange, scoreSeason } from "../scripts/scoring.mjs";

const start = "2026-09-29";
const second = "2026-09-30";
const through = "2026-10-01";
const ids = ["pool-01", "pool-02", "pool-03"];

function draftState() {
  return {
    schemaVersion: 1,
    originalDraft: ids.map((id, index) => ({
      id, slots: [{ slot: 1, draftRound: 1, playerId: index + 1 }],
    })),
    amendments: [],
  };
}

function facts() {
  return {
    schemaVersion: 1, start, through,
    days: [
      { date: start, games: [[100, [[1, "TOR", 1, 0, 1], [2, "MTL", 0, 1, 1], [4, "MTL", 2, 1, 1]]]] },
      { date: second, games: [] },
      { date: through, games: [[101, [[2, "MTL", 1, 2, 1], [3, "TOR", 0, 0, 0], [4, "TOR", 0, 0, 1]]]] },
    ],
  };
}

function batch(effectiveDate, changes) {
  return { batchId: "test-01", effectiveDate, approvedDate: through, changes };
}

test("regular-season points, zero days, rank ties and range efficiency", () => {
  const season = scoreSeason(facts(), draftState(), 1);
  assert.deepEqual(season.days.map(day => Object.values(day.cumulative)), [[1, 1, 0], [1, 1, 0], [1, 4, 0]]);
  assert.deepEqual(Object.values(season.days[0].rank), [1, 1, 3]);
  assert.deepEqual(Object.values(season.days[2].rankChange), [-1, 0, 0]);
  assert.deepEqual(season.days.map(day => day.benchmark), [4.5, 9, 13.5]);
  assert.deepEqual(Object.values(season.days[2].pointsBehindThird), [0, 0, 0]);
  const range = scoreRange(season, second, through);
  assert.deepEqual(Object.values(range.points), [0, 3, 0]);
  assert.deepEqual(Object.values(range.pointsPerPlayerGame), [null, 3, null]);
  assert.equal(range.players.length, 1);
});

test("a retroactive batch swaps rosters simultaneously and preserves draft provenance", () => {
  const state = draftState();
  state.amendments.push(batch(start, [
    { contestantId: ids[0], removePlayerId: 1, addPlayerId: 2 },
    { contestantId: ids[1], removePlayerId: 2, addPlayerId: 4 },
  ]));
  const initial = structuredClone(state);
  const result = scoreSeason(facts(), state, 1);
  assert.deepEqual(Object.values(result.days[2].cumulative), [4, 3, 0]);
  assert.equal(result.playerTotals[ids[1]][4].games, 2);
  assert.equal(result.officialRosters[0].slots[0].draftRound, null);
  assert.deepEqual(state, initial);
  state.amendments[0].changes.reverse();
  assert.deepEqual(scoreSeason(facts(), state, 1), result);
});

test("custom effective dates preserve previous results and player credit", () => {
  const state = draftState();
  state.amendments.push(batch(through, [{ contestantId: ids[0], removePlayerId: 1, addPlayerId: 4 }]));
  const result = scoreSeason(facts(), state, 1);
  assert.deepEqual(result.days.map(day => day.cumulative[ids[0]]), [1, 1, 1]);
  assert.equal(result.playerTotals[ids[0]][1].games, 1);
  assert.equal(result.playerTotals[ids[0]][4].games, 1);
});

test("incomplete and duplicate data and roster claims fail as a batch", () => {
  const invalid = facts();
  invalid.days.splice(1, 1);
  assert.throws(() => scoreSeason(invalid, draftState(), 1), /scoring day/);
  const duplicate = facts();
  duplicate.days[2].games[0][0] = 100;
  assert.throws(() => scoreSeason(duplicate, draftState(), 1), /repeated NHL game/);
  const state = draftState();
  state.amendments.push(batch(start, [{ contestantId: ids[0], removePlayerId: 1, addPlayerId: 2 }]));
  assert.throws(() => scoreSeason(facts(), state, 1), /multiple roster slots/);
});

test("scenario trades are atomic, keep earlier games and leave official rosters intact", () => {
  const state = draftState();
  const initial = structuredClone(state);
  const scenario = [{ date: second, changes: [
    { contestantId: ids[1], removePlayerId: 2, addPlayerId: 1 },
    { contestantId: ids[0], removePlayerId: 1, addPlayerId: 2 },
  ] }];
  const result = scoreSeason(facts(), state, 1, scenario);
  assert.deepEqual(result.days.map(day => Object.values(day.cumulative)), [[1, 1, 0], [1, 1, 0], [4, 1, 0]]);
  assert.deepEqual(state, initial);
  assert.equal(result.officialRosters[0].slots[0].draftRound, null);
  assert.throws(() => scoreSeason(facts(), state, 1, [{ ...scenario[0], changes: [scenario[0].changes[0]] }]),
    /multiple roster slots/);
});

test("later official changes replace scenario slots and invalid dates are rejected", () => {
  const state = draftState();
  state.amendments.push(batch(through, [{ contestantId: ids[0], removePlayerId: 1, addPlayerId: 4 }]));
  const change = { contestantId: ids[0], removePlayerId: 1, addPlayerId: 5 };
  const output = scoreSeason(facts(), state, 1, [{ date: start, changes: [change] }]);
  assert.equal(output.officialRosters[0].slots[0].playerId, 4);
  assert.equal(output.playerTotals[ids[0]][4].games, 1);
  assert.throws(() => scoreSeason(facts(), state, 1, [{ date: "2026-10-02", changes: [change] }]), /available season/);
});
