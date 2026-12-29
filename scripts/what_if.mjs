import { rosterTimeline, scenarioTimeline, scoreRange, scoreSeason } from "./scoring.mjs";

/** Turn editor rows into chronological, simultaneous batches. */
export function scenarioBatches(rows, knownIds) {
  const byDate = new Map();
  for (const { date, contestantId, removePlayerId, addPlayerId } of rows) {
    if (!contestantId || !removePlayerId || !addPlayerId) throw new Error("Complete each substitution row.");
    if (!knownIds.has(addPlayerId)) throw new Error("Choose an incoming player from the NHL list.");
    if (!byDate.has(date)) byDate.set(date, []);
    byDate.get(date).push({ contestantId, removePlayerId, addPlayerId });
  }
  return [...byDate].sort(([a], [b]) => a.localeCompare(b)).map(([date, changes]) => ({ date, changes }));
}

export function rosterBeforeSubstitution(payload, rows, date) {
  const { scoring, rosters, catalogue } = payload;
  const knownIds = new Set(Object.keys(catalogue).map(Number));
  const earlier = rows.filter(row => row.date && row.date < date && row.contestantId && row.removePlayerId && row.addPlayerId);
  try {
    return scenarioTimeline(rosters, scoring.start, date, scenarioBatches(earlier, knownIds)).at(-1).rosters;
  } catch {
    return rosterTimeline(rosters, scoring.start, date).at(-1).rosters;
  }
}

function summarizePlayerLines(days) {
  const byOwner = new Map();
  for (const day of days) {
    for (const { owner, playerId, points } of day.players) {
      if (!byOwner.has(owner)) byOwner.set(owner, new Map());
      const totals = byOwner.get(owner);
      totals.set(playerId, (totals.get(playerId) ?? 0) + points);
    }
  }
  return byOwner;
}

// All three protected views share a single read-only request per page.
let scoringRequest;
export function loadScoringPayload(pool) {
  return scoringRequest ??= fetch(new URL("./scoring.json", import.meta.url), { cache: "no-store" })
    .then(response => {
      if (!response.ok) throw new Error("The protected scoring data could not be loaded.");
      return response.json();
    }).then(payload => {
      if (payload.scoring.start !== pool.start || payload.scoring.through !== pool.end) {
        throw new Error("The protected scoring snapshot does not match this dashboard.");
      }
      return payload;
    }).catch(error => { scoringRequest = undefined; throw error; });
}

const seasonFacts = new WeakMap();
export function nhlSeasonStats(scoring, weekStart) {
  const cached = seasonFacts.get(scoring);
  if (cached?.weekStart === weekStart) return cached.players;
  const players = new Map();
  for (const { date, games } of scoring.days) {
    for (const [, lines] of games) {
      for (const [id, , goals, assists, played] of lines) {
        if (!played) continue;
        if (!players.has(id)) players.set(id, { goals: 0, assists: 0, games: 0, points: 0, night: null, week: null });
        const player = players.get(id);
        const points = goals + assists;
        player.goals += goals;
        player.assists += assists;
        player.games++;
        player.points += points;
        if (date === scoring.through) player.night = (player.night ?? 0) + points;
        if (date >= weekStart) player.week = (player.week ?? 0) + points;
      }
    }
  }
  seasonFacts.set(scoring, { weekStart, players });
  return players;
}

const noAppearances = Object.freeze({ goals: 0, assists: 0, games: 0, points: 0, night: null, week: null });

/** One NHL identity per catalogue entry, ranked by full-season NHL points. */
export function incomingPlayerChoices(payload, weekStart) {
  const stats = nhlSeasonStats(payload.scoring, weekStart);
  return Object.entries(payload.catalogue).map(([id, profile]) => ({
    id: Number(id), profile, nhl: stats.get(Number(id)) ?? noAppearances,
  })).sort((a, b) => b.nhl.points - a.nhl.points ||
    a.profile.name.localeCompare(b.profile.name, "en-CA") || a.id - b.id);
}

/** All known NHL players outside the displayed end-of-season roster snapshot. */
export function undraftedPlayerRows(payload, playerBoard) {
  const owned = new Set(playerBoard.rows.filter(row => row.current !== false && !row.officialOnly).map(row => row.id));
  return incomingPlayerChoices(payload, playerBoard.start).filter(({ id }) => !owned.has(id)).map(({ id, profile, nhl }) => ({
    id, name: profile.name, owner: null, team: profile.currentTeam ?? profile.lastBoxscoreTeam ?? "",
    pos: profile.position || "—", round: null, current: true, nhl,
    total: nhl.points, night: nhl.night, week: nhl.week,
    tonight: profile.tonight ?? null, injury: profile.injury ?? null,
  }));
}

export function makeComparison(pool, payload, rows, actual = scoreSeason(payload.scoring, payload.rosters)) {
  const knownIds = new Set(Object.keys(payload.catalogue).map(Number));
  const hypothetical = scoreSeason(payload.scoring, payload.rosters, 12, scenarioBatches(rows, knownIds));
  return projectComparison(pool, payload, actual, hypothetical);
}

export function makeOriginalComparison(pool, payload) {
  const actual = scoreSeason(payload.scoring, payload.rosters);
  verifyDashboardBaseline(pool, payload, actual);
  const original = scoreSeason(payload.scoring, {...payload.rosters, amendments: []});
  return projectComparison(pool, payload, actual, original);
}

function projectComparison(pool, payload, actual, hypothetical) {
  const ids = payload.rosters.originalDraft.map(({ id }) => id);
  const names = Object.fromEntries(ids.map((id, i) => [id, pool.contestants[i].name]));
  const idsByName = new Map(ids.map(id => [names[id], id]));
  const named = values => Object.fromEntries(ids.map(id => [names[id], values[id]]));
  const last = hypothetical.days.at(-1);
  const contestants = ids.map((id, i) => ({ ...pool.contestants[i], actualPoints: last.cumulative[id] }));
  const history = hypothetical.days.map(day => ({ date: day.date, "Median Pace": day.benchmark, ...named(day.cumulative) }));
  const ranks = hypothetical.days.map(day => named(day.rank));
  const schedule = pool.playerBoard;
  const nhl = nhlSeasonStats(payload.scoring, schedule.start);
  const officialRows = new Map(schedule.rows.map(row => [row.id, row]));
  for (const row of schedule.rows.filter(row => row.current !== false)) officialRows.set(row.id,row);
  const week = summarizePlayerLines(hypothetical.days.filter(day => day.date >= schedule.start));
  const night = summarizePlayerLines([last]);
  const boardRows = [];
  for (const { id, slots } of hypothetical.officialRosters) {
    const current = new Map(slots.map(slot => [slot.playerId, slot]));
    const original = payload.rosters.originalDraft.find(entry => entry.id === id);
    for (const [key, totals] of Object.entries(hypothetical.playerTotals[id])) {
      const playerId = Number(key);
      const official = officialRows.get(playerId);
      const profile = payload.catalogue[key];
      const currentSlot = current.get(playerId);
      const round = currentSlot ? currentSlot.draftRound : original.slots.find(slot => slot.playerId === playerId)?.draftRound ?? null;
      const dayPoints = night.get(id)?.get(playerId) ?? null;
      boardRows.push({
        ...official, id: playerId, name: official?.name ?? profile?.name ?? `NHL #${key}`,
        owner: names[id], team: profile?.currentTeam ?? official?.team ?? profile?.lastBoxscoreTeam ?? "",
        pos: official?.pos ?? profile?.position ?? "—", round,
        injury: profile?.injury ?? official?.injury ?? null,
        tonight: profile?.tonight ?? official?.tonight ?? null,
        nhl: nhl.get(playerId) ?? noAppearances,
        total: totals.points, pointsPerGame: totals.games ? totals.points / totals.games : null,
        goals: totals.goals, assists: totals.assists, games: totals.games,
        night: dayPoints, playedLastNight: dayPoints !== null,
        week: week.get(id)?.get(playerId) ?? null, current: Boolean(currentSlot),
      });
    }
  }
  const projectedKeys = new Set(boardRows.map(row => JSON.stringify([row.owner, row.id])));
  for (const row of schedule.rows) {
    if (!projectedKeys.has(JSON.stringify([row.owner, row.id]))) {
      boardRows.push({ ...row, nhl: nhl.get(row.id) ?? noAppearances, total: 0, pointsPerGame: null, goals: 0, assists: 0, games: 0,
        night: null, week: null, playedLastNight: false, current: false, officialOnly: true });
    }
  }
  let cachedRange;
  return {
    pool: { ...pool, history, contestants, playerBoard: { ...schedule, rows: boardRows } },
    ranks, actual, hypothetical, idsByName,
    range(first, lastDate) {
      if (cachedRange?.first !== first || cachedRange.last !== lastDate) {
        cachedRange = { first, last: lastDate, actual: scoreRange(actual, first, lastDate),
          hypothetical: scoreRange(hypothetical, first, lastDate) };
      }
      return cachedRange;
    },
  };
}

export function verifyDashboardBaseline(pool, payload, actual) {
  const ids = payload.rosters.originalDraft.map(({ id }) => id);
  if (pool.history.length !== actual.days.length ||
      pool.history.some((row, i) => row.date !== actual.days[i].date ||
        pool.contestants.some(({ name }, j) => row[name] !== actual.days[i].cumulative[ids[j]])) ||
      pool.contestants.some(({ actualPoints }, i) => actualPoints !== actual.days.at(-1).cumulative[ids[i]])) {
    throw new Error("What If scoring does not match the published standings.");
  }
}
