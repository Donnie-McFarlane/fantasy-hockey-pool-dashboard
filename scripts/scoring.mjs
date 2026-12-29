/** Roster and scoring calculations shared by Node and browser consumers. */
export const ROSTER_SCHEMA = 1;
export const SCORING_SCHEMA = 1;
export const BENCHMARK_POINTS_PER_DAY = 4.5;

function check(condition, message) {
  if (!condition) throw new Error(message);
}

function isDate(value) {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
    && new Date(value).toJSON()?.slice(0, 10) === value;
}

function nextDay(date) {
  return new Date(Date.parse(date) + 86400000).toISOString().slice(0, 10);
}

function positiveId(value) {
  return Number.isSafeInteger(value) && value > 0;
}

function wholePoints(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function byContestant(rosters) {
  return Object.fromEntries(rosters.map(({ id }) => [id, 0]));
}

export function validateDraft(draft, rosterSize = 12) {
  check(Array.isArray(draft) && draft.length > 0, "Original draft is missing");
  const contestants = new Set();
  const players = new Set();
  for (const { id, slots } of draft) {
    check(typeof id === "string" && /^pool-\d+$/.test(id) && !contestants.has(id),
      "Invalid or duplicate contestant ID");
    contestants.add(id);
    check(slots.length === rosterSize, "Incorrect roster size");
    for (const [index, { playerId, slot, draftRound }] of slots.entries()) {
      check(slot === index + 1 && draftRound === slot, "Invalid original draft provenance");
      check(positiveId(playerId) && !players.has(playerId), "Invalid or duplicate drafted NHL ID");
      players.add(playerId);
    }
  }
}

function applyBatch(draft, changes) {
  // Each outgoing player is resolved against the starting roster so a trade or
  // a cycle of claims has one result regardless of the order of its rows.
  const rosters = new Map(draft.map(({ id, slots }) => [id, slots.map(slot => ({ ...slot }))]));
  const changedSlots = new Set();
  for (const { contestantId, removePlayerId, addPlayerId } of changes) {
    check(positiveId(addPlayerId) && addPlayerId !== removePlayerId, "Invalid replacement NHL ID");
    const original = draft.find(({ id }) => id === contestantId);
    const index = original?.slots.findIndex(({ playerId }) => playerId === removePlayerId) ?? -1;
    check(index >= 0, "Outgoing player is missing from this roster");
    const key = `${contestantId}:${index}`;
    check(!changedSlots.has(key), "Replacement targets a slot more than once");
    changedSlots.add(key);
    const slot = rosters.get(contestantId)[index].slot;
    rosters.get(contestantId)[index] = { playerId: addPlayerId, slot, draftRound: null };
  }

  const next = [...rosters].map(([id, slots]) => ({ id, slots }));
  compareRosters(next);
  return next;
}

export function rosterTimeline(state, start, through, rosterSize = 12) {
  check(state?.schemaVersion === ROSTER_SCHEMA, "Unsupported roster schema");
  check(isDate(start) && isDate(through) && start <= through, "Invalid scoring bounds");
  validateDraft(state.originalDraft, rosterSize);
  check(Array.isArray(state.amendments), "Roster amendment list is missing");

  const ids = new Set();
  const timeline = [{ date: start, rosters: state.originalDraft }];
  let rosters = state.originalDraft;
  let lastDate = "";
  for (const { batchId, approvedDate, effectiveDate, changes } of state.amendments) {
    check(typeof batchId === "string" && /^[a-zA-Z0-9-]+$/.test(batchId)
      && !ids.has(batchId), "Invalid or duplicate roster amendment batch");
    ids.add(batchId);
    check(isDate(approvedDate) && isDate(effectiveDate) && effectiveDate >= start
      && effectiveDate > lastDate, "Amendment dates must be distinct and in scoring order");
    check(Array.isArray(changes) && changes.length > 0, "Amendment batch is empty");
    rosters = applyBatch(rosters, changes);
    lastDate = effectiveDate;
    if (effectiveDate <= through) {
      if (effectiveDate === start) timeline[0] = { date: start, rosters };
      else timeline.push({ date: effectiveDate, rosters });
    }
  }
  return timeline;
}

function ranks(points) {
  const totals = Object.values(points);
  return Object.fromEntries(Object.entries(points).map(([id, total]) =>
    [id, 1 + totals.filter(other => other > total).length]));
}

function compareRosters(rosters) {
  const players = rosters.flatMap(({ slots }) => slots.map(({ playerId }) => playerId));
  check(new Set(players).size === players.length, "An NHL player belongs to multiple roster slots");
}

/** Apply hypothetical batches while retaining later official changes to the affected slots. */
export function scenarioTimeline(state, start, through, batches, rosterSize = 12) {
  const official = rosterTimeline(state, start, through, rosterSize);
  const changesByDate = new Map();
  for (const { date, changes } of batches) {
    check(isDate(date) && date >= start && date <= through, "Choose a date within the available season");
    check(!changesByDate.has(date), "Group substitutions on the same date into a single batch");
    check(Array.isArray(changes) && changes.length, "Add at least one substitution per date");
    changesByDate.set(date, changes);
  }
  const officialByDate = new Map(official.map(({ date, rosters }) => [date, rosters]));
  const dates = [...new Set([...officialByDate.keys(), ...changesByDate.keys()])].sort();
  let officialRosters = official[0].rosters;
  let rosters = officialRosters;
  return dates.map(date => {
    const nextOfficial = officialByDate.get(date);
    if (nextOfficial && nextOfficial !== officialRosters) {
      rosters = rosters.map(({ id, slots }, index) => ({ id, slots: slots.map((slot, slotIndex) => {
        const oldOfficial = officialRosters[index].slots[slotIndex];
        const newOfficial = nextOfficial[index].slots[slotIndex];
        return oldOfficial.playerId === newOfficial.playerId ? slot : newOfficial;
      }) }));
      officialRosters = nextOfficial;
    }
    try {
      if (changesByDate.has(date)) rosters = applyBatch(rosters, changesByDate.get(date));
      else compareRosters(rosters);
    } catch (error) {
      throw new Error(`${date}: ${error.message}`);
    }
    return { date, rosters };
  });
}

export function scoreSeason(scoring, rosterState, rosterSize = 12, scenario = []) {
  check(scoring?.schemaVersion === SCORING_SCHEMA, "Unsupported NHL scoring schema");
  const { start, through, days } = scoring;
  const timeline = scenario.length
    ? scenarioTimeline(rosterState, start, through, scenario, rosterSize)
    : rosterTimeline(rosterState, start, through, rosterSize);
  const cumulative = byContestant(rosterState.originalDraft);
  const playerTotals = Object.fromEntries(rosterState.originalDraft.map(({ id }) => [id, {}]));
  const gameIds = new Set();
  const result = [];
  let date = start;
  let periodIndex = 0;
  let owners = new Map();

  for (const [index, day] of days.entries()) {
    check(day.date === date && date <= through, "Missing or out-of-order scoring day");
    if (timeline[periodIndex]?.date === date) {
      owners = new Map(timeline[periodIndex].rosters.flatMap(({ id, slots }) =>
        slots.map(({ playerId }) => {
          playerTotals[id][playerId] ??= { goals: 0, assists: 0, games: 0, points: 0 };
          return [playerId, id];
        })));
      periodIndex++;
    }
    const daily = byContestant(rosterState.originalDraft);
    const players = [];
    for (const [gameId, lines] of day.games) {
      check(positiveId(gameId) && !gameIds.has(gameId), "Invalid or repeated NHL game");
      gameIds.add(gameId);
      check(Array.isArray(lines) && lines.length > 0, "NHL game has no player rows");
      const seen = new Set();
      for (const [playerId, team, goals, assists, played] of lines) {
        check(positiveId(playerId) && !seen.has(playerId), "Invalid or repeated NHL player in game");
        seen.add(playerId);
        check(typeof team === "string" && /^[A-Z]{2,3}$/.test(team)
          && wholePoints(goals) && wholePoints(assists) && [0, 1].includes(played)
          && (played || (!goals && !assists)), "Invalid NHL player scoring line");
        const owner = owners.get(playerId);
        if (!owner || !played) continue;
        const points = goals + assists;
        const total = playerTotals[owner][playerId];
        total.goals += goals;
        total.assists += assists;
        total.games++;
        total.points += points;
        daily[owner] += points;
        players.push({ owner, playerId, gameId, team, goals, assists, points });
      }
    }
    for (const id of Object.keys(cumulative)) cumulative[id] += daily[id];
    const rank = ranks(cumulative);
    const previous = result.at(-1)?.rank;
    const rankChange = Object.fromEntries(Object.entries(rank).map(([id, place]) =>
      [id, previous ? previous[id] - place : 0]));
    const ordered = Object.values(cumulative).sort((a, b) => b - a);
    const pointsBehindLeader = {};
    const pointsBehindThird = {};
    const pointsPerDay = {};
    for (const [id, total] of Object.entries(cumulative)) {
      pointsBehindLeader[id] = ordered[0] - total;
      pointsBehindThird[id] = ordered.length < 3 ? null : Math.max(0, ordered[2] - total);
      pointsPerDay[id] = total / (index + 1);
    }
    result.push({
      date, daily, cumulative: { ...cumulative }, players, rank, rankChange,
      pointsBehindLeader, pointsBehindThird, pointsPerDay,
      benchmark: (index + 1) * BENCHMARK_POINTS_PER_DAY,
    });
    date = nextDay(date);
  }
  check(date === nextDay(through), "Scoring coverage does not reach the requested cutoff");
  return { days: result, playerTotals, officialRosters: timeline.at(-1).rosters };
}

/** Inclusive range totals, with standings measured at the end of the range. */
export function scoreRange(season, first, last) {
  check(isDate(first) && isDate(last) && first <= last, "Invalid scoring window");
  const start = season.days.findIndex(day => day.date === first);
  const end = season.days.findIndex(day => day.date === last);
  check(start >= 0 && end >= start, "Scoring window is outside the season");
  const previous = season.days[start - 1];
  const finish = season.days[end];
  const points = {};
  const rankChange = {};
  const pointsPerDay = {};
  const played = {};
  for (const [id, total] of Object.entries(finish.cumulative)) {
    points[id] = total - (previous?.cumulative[id] ?? 0);
    rankChange[id] = previous ? previous.rank[id] - finish.rank[id] : 0;
    pointsPerDay[id] = points[id] / (end - start + 1);
    played[id] = 0;
  }
  const players = season.days.slice(start, end + 1).flatMap(day =>
    day.players.map(line => ({ date: day.date, ...line })));
  for (const { owner } of players) played[owner]++;
  return {
    points, rank: finish.rank, rankChange, pointsPerDay, players, played,
    pointsPerPlayerGame: Object.fromEntries(Object.keys(points).map(id =>
      [id, played[id] ? points[id] / played[id] : null])),
  };
}
