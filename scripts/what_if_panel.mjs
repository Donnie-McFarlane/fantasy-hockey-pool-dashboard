import { scoreSeason } from "./scoring.mjs";
import { makeComparison, rosterBeforeSubstitution, verifyDashboardBaseline } from "./what_if.mjs";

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
  const response = await fetch(new URL("./scoring.json", import.meta.url), { cache: "no-store" });
  if (!response.ok) throw new Error("The protected scoring data could not be loaded.");
  const payload = await response.json();
  const actual = scoreSeason(payload.scoring, payload.rosters);
  verifyDashboardBaseline(pool, payload, actual);
  const ids = payload.rosters.originalDraft.map(({ id }) => id);
  const owners = Object.fromEntries(ids.map((id, i) => [id, pool.contestants[i].name]));
  const profiles = { ...payload.catalogue };
  for (const player of pool.playerBoard.rows) {
    profiles[player.id] ??= { name: player.name, position: player.pos, lastBoxscoreTeam: player.team };
  }
  const searchData = Object.entries(payload.catalogue).map(([id, profile]) => ({
    id: Number(id),
    label: [profile.name, profile.lastBoxscoreTeam, profile.position].filter(Boolean).join(" · "),
    search: key([profile.name, profile.lastBoxscoreTeam, profile.position, id].join(" ")),
  })).sort((a, b) => a.label.localeCompare(b.label, "en-CA"));
  const choices = new Map(searchData.map(entry => [entry.id, entry.label]));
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
    const edits = values();
    const byDate = new Map();
    for (const { row, from } of editorRows) {
      const date = row.date >= pool.start && row.date <= pool.end ? row.date : pool.start;
      if (!byDate.has(date)) byDate.set(date, rosterBeforeSubstitution(payload, edits, date));
      const roster = byDate.get(date).find(({ id }) => id === row.contestantId);
      from.replaceChildren(option("", "Choose a player"));
      for (const { playerId } of roster?.slots ?? []) from.add(option(playerId, playerName(playerId)));
      if (row.removePlayerId && !Array.from(from.options).some(o => o.value === String(row.removePlayerId))) {
        from.add(option(row.removePlayerId, playerName(row.removePlayerId) + " (review selection)"));
      }
      from.value = row.removePlayerId || "";
      from.disabled = !row.contestantId;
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
    function matches(input) {
      const query = key(input);
      const selected = row.addPlayerId;
      incoming.replaceChildren(option("", "Choose a player"));
      if (selected) incoming.add(option(selected, choices.get(selected)));
      const tokens = query.split(/\s+/).filter(Boolean);
      const found = searchData.filter(entry => entry.id !== selected && tokens.every(token => entry.search.includes(token)));
      for (const entry of found.slice(0, 60)) incoming.add(option(entry.id, entry.label));
      incoming.value = selected || "";
      help.textContent = !query ? "" : found.length > 60 ? "Showing 60 matches. Narrow the search to see more."
        : found.length || selected ? "" : "No players match.";
    }
    const help = element("small");
    help.className = "wi-help";
    search.addEventListener("input", () => matches(search.value));
    date.addEventListener("change", () => { row.date = date.value; changed(); });
    owner.addEventListener("change", () => {
      row.contestantId = owner.value;
      row.removePlayerId = 0;
      changed();
    });
    from.addEventListener("change", () => { row.removePlayerId = Number(from.value); changed(); });
    incoming.addEventListener("change", () => { row.addPlayerId = Number(incoming.value); changed(); });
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
    footer.append(help, remove);
    item.append(heading, fields, footer);
    list.append(item);
    editorRows.push({ row, item, from, heading, incoming });
    matches("");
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
