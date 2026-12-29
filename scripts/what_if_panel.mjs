import { scoreSeason } from "./scoring.mjs";
import { incomingPlayerChoices, loadScoringPayload, makeComparison, rosterBeforeSubstitution, verifyDashboardBaseline } from "./what_if.mjs";

function key(value) {
  return value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();
}

function element(tag, label) {
  const node = document.createElement(tag);
  if (label !== undefined) node.textContent = label;
  return node;
}

function option(value, label) {
  return new Option(label, value);
}

let labelNumber = 0;
function labeled(label, control) {
  const wrap = element("label");
  const caption = element("span", label);
  caption.id = `what-if-label-${++labelNumber}`;
  control.setAttribute("aria-labelledby", caption.id);
  wrap.append(caption, control);
  return wrap;
}

export async function mountWhatIf(root, pool, onChange) {
  const payload = await loadScoringPayload(pool);
  const actual = scoreSeason(payload.scoring, payload.rosters);
  verifyDashboardBaseline(pool, payload, actual);
  const ids = payload.rosters.originalDraft.map(({ id }) => id);
  const owners = Object.fromEntries(ids.map((id, i) => [id, pool.contestants[i].name]));
  const profiles = { ...payload.catalogue };
  for (const player of pool.playerBoard.rows) {
    profiles[player.id] ??= { name: player.name, position: player.pos, lastBoxscoreTeam: player.team };
  }
  const searchData = incomingPlayerChoices(payload, pool.playerBoard.start).map(({ id, profile, nhl }) => ({
    id,
    label: [profile.name, nhl.points + " pts", profile.currentTeam ?? profile.lastBoxscoreTeam, profile.position].filter(Boolean).join(" · "),
    search: key([profile.name, profile.currentTeam ?? profile.lastBoxscoreTeam, profile.position, id].join(" ")),
  }));
  const playerName = id => profiles[id]?.name ?? `NHL #${id}`;
  const form = root.querySelector("form");
  const list = root.querySelector(".wi-edits");
  const error = root.querySelector(".wi-error");
  const status = root.querySelector(".wi-status");
  const indicator = root.querySelector(".wi-indicator");
  const undo = form.querySelector("[data-wi-undo]");
  const reset = form.querySelector("[data-wi-reset]");
  const add = form.querySelector("[data-wi-add]");
  const submit = form.querySelector("[type=submit]");
  let applied = [];
  let history = [];
  let editorRows = [];

  function blank() {
    return { date: pool.start, contestantId: "", removePlayerId: 0, addPlayerId: 0 };
  }

  function values() {
    return editorRows.map(({ row }) => ({ ...row }));
  }

  function updateOutgoing() {
    const effectiveDate = row => row.date >= pool.start && row.date <= pool.end ? row.date : pool.start;
    const byDate = new Map();
    for (const { row, from, refreshIncoming } of [...editorRows].sort((a,b) => effectiveDate(a.row).localeCompare(effectiveDate(b.row)))) {
      const date = effectiveDate(row);
      if (!byDate.has(date)) byDate.set(date, rosterBeforeSubstitution(payload, values(), date));
      const roster = byDate.get(date).find(({ id }) => id === row.contestantId);
      from.replaceChildren(option("", "Choose a player"));
      for (const { playerId } of roster?.slots ?? []) from.add(option(playerId, playerName(playerId)));
      if (row.removePlayerId && !Array.from(from.options).some(o => o.value === String(row.removePlayerId))) {
        from.add(option(row.removePlayerId, playerName(row.removePlayerId) + " (review selection)"));
      }
      from.value = row.removePlayerId || "";
      from.disabled = !row.contestantId;
      refreshIncoming(new Set(byDate.get(date).flatMap(({ slots }) => slots.map(slot => slot.playerId))));
    }
  }

  function installRow(row) {
    const item = element("fieldset");
    item.className = "wi-row";
    const heading = element("legend");
    const date = element("input");
    date.type = "date";
    date.min = pool.start;
    date.max = pool.end;
    date.required = true;
    date.value = row.date;
    const owner = element("select");
    owner.required = true;
    owner.add(option("", "Select"));
    for (const id of ids) owner.add(option(id, owners[id]));
    owner.value = row.contestantId;
    const from = element("select");
    from.required = true;
    from.value = row.removePlayerId || "";
    const incoming = element("select");
    incoming.required = true;
    const search = element("input");
    search.type = "search";
    search.autocomplete = "off";
    search.placeholder = "Search name or team";
    const undraftedOnly = element("input");
    undraftedOnly.type = "checkbox";
    const filterLabel = element("label");
    filterLabel.className = "wi-undrafted";
    filterLabel.append(undraftedOnly, element("span", "Undrafted only"));
    let occupied = new Set(), clearedSelection = false;
    const help = element("small");
    help.className = "wi-help";
    help.setAttribute("role", "status");
    function matches() {
      const tokens = key(search.value).split(/\s+/).filter(Boolean);
      const eligible = searchData.filter(entry => !undraftedOnly.checked || !occupied.has(entry.id));
      // A selection remains visible while searching, but never bypasses the roster filter.
      if (undraftedOnly.checked && occupied.has(row.addPlayerId)) { row.addPlayerId = 0; clearedSelection = true; }
      const selected = row.addPlayerId;
      const found = eligible.filter(entry => tokens.every(token => entry.search.includes(token)));
      const shown = found.slice(0, 60);
      if (selected && !shown.some(entry => entry.id === selected)) {
        const entry = eligible.find(entry => entry.id === selected);
        if (entry) shown.push(entry);
        shown.sort((a, b) => searchData.indexOf(a) - searchData.indexOf(b));
      }
      incoming.replaceChildren(option("", "Choose a player"));
      for (const entry of shown) incoming.add(option(entry.id, entry.label));
      incoming.value = selected || "";
      help.textContent = clearedSelection ? "Selection cleared: player is already on a roster." : found.length > 60 ? "Showing top 60 matches by season points. Narrow the search to see more."
        : found.length ? "" : "No players match.";
    }
    function refreshIncoming(nextOccupied) {
      occupied = nextOccupied;
      matches();
    }
    search.addEventListener("input", () => { clearedSelection = false; matches(); });
    undraftedOnly.addEventListener("change", () => { clearedSelection = false; changed(); });
    date.addEventListener("change", () => { row.date = date.value; changed(); });
    owner.addEventListener("change", () => {
      row.contestantId = owner.value;
      row.removePlayerId = 0;
      changed();
    });
    from.addEventListener("change", () => { row.removePlayerId = Number(from.value); changed(); });
    incoming.addEventListener("change", () => { clearedSelection = false; row.addPlayerId = Number(incoming.value); changed(); });
    const remove = element("button", "Remove row");
    remove.type = "button";
    remove.className = "secondary-btn wi-remove";
    remove.addEventListener("click", () => {
      editorRows = editorRows.filter(entry => entry.item !== item);
      item.remove();
      if (!editorRows.length) installRow(blank());
      changed();
      add.focus();
    });
    const fields = element("div");
    fields.className = "wi-fields";
    const searchField = labeled("Find an NHL player", search);
    help.id = search.getAttribute("aria-labelledby") + "-help";
    search.setAttribute("aria-describedby", help.id);
    fields.append(labeled("Effective date", date), labeled("Contestant", owner), labeled("Outgoing player", from),
      searchField, labeled("Incoming player", incoming));
    const footer = element("div");
    footer.className = "wi-row-footer";
    footer.append(filterLabel, help, remove);
    item.append(heading, fields, footer);
    list.append(item);
    editorRows.push({ row, item, from, heading, incoming, refreshIncoming });
    return date;
  }

  function changed() {
    error.textContent = "";
    editorRows.forEach(({ heading }, i) => { heading.textContent = `Substitution ${i + 1}`; });
    updateOutgoing();
    const dirty = JSON.stringify(values()) !== JSON.stringify(applied.length ? applied : [blank()]);
    submit.disabled = !dirty;
    reset.disabled = !applied.length && !dirty;
  }

  function replaceRows(rows) {
    editorRows = [];
    list.replaceChildren();
    for (const row of rows.length ? rows : [blank()]) installRow({ ...row });
    changed();
  }

  function activate(next, comparison = next.length ? makeComparison(pool, payload, next, actual) : null) {
    onChange(comparison);
    applied = next;
    indicator.hidden = !next.length;
    status.textContent = next.length ? `${next.length} applied · season through ${pool.end}` : "Official results";
    undo.disabled = !history.length;
    replaceRows(next);
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    try {
      const next = values();
      const comparison = makeComparison(pool, payload, next, actual);
      history.push(applied);
      activate(next, comparison);
    } catch (issue) {
      error.textContent = issue.message;
    }
  });
  add.addEventListener("click", () => {
    installRow(blank()).focus();
    changed();
  });
  reset.addEventListener("click", () => {
    if (applied.length) history.push(applied);
    activate([]);
  });
  undo.addEventListener("click", () => {
    if (history.length) activate(history.pop());
  });
  replaceRows([]);
  root.querySelector(".wi-loading").hidden = true;
  form.hidden = false;
  status.textContent = "Official results";
}
