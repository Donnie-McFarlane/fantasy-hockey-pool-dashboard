import { normalizeRosterCsv } from "./tally_csv.mjs";

const element = id => document.getElementById(id);
const encoder = new TextEncoder();
const decoder = new TextDecoder();
const uploadContext = encoder.encode("batspool-roster-upload-v1");
const reviewContext = encoder.encode("batspool-roster-review-v1");
const bytes = value => Uint8Array.from(atob(value.trim()), char => char.charCodeAt(0));
const base64 = value => btoa(Array.from(new Uint8Array(value), byte => String.fromCharCode(byte)).join(""));
const keyOf = value => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();

function node(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}

function download(name, value, type) {
  const link = node("a");
  link.href = URL.createObjectURL(new Blob([value], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
}

function table(title, headers, rows) {
  const wrap = node("div");
  wrap.className = "scroll";
  wrap.tabIndex = 0;
  wrap.setAttribute("aria-label", title);
  const grid = node("table");
  grid.createCaption().textContent = title;
  const head = grid.createTHead().insertRow();
  for (const header of headers) {
    const th = node("th", header);
    th.scope = "col";
    head.append(th);
  }
  const body = grid.createTBody();
  for (const values of rows) {
    const tr = body.insertRow();
    for (const value of values) tr.insertCell().textContent = value ?? "—";
  }
  wrap.append(grid);
  return wrap;
}

async function encryptCsv(csv, publicKey, reviewKey) {
  const key = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const rsa = await crypto.subtle.importKey("spki", bytes(publicKey), { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const wrapped = await crypto.subtle.encrypt("RSA-OAEP", rsa, await crypto.subtle.exportKey("raw", key));
  const sealed = await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce, additionalData: uploadContext }, key,
    encoder.encode(JSON.stringify({ csv, reviewKey })));
  return [wrapped, nonce, sealed].map(base64).join(".");
}

async function openReview(envelope, reviewKey) {
  if (envelope.version !== 1) throw new Error("Choose a supported encrypted review file.");
  const key = await crypto.subtle.importKey("raw", bytes(reviewKey), "AES-GCM", false, ["decrypt"]);
  const opened = await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(envelope.nonce), additionalData: reviewContext },
    key, bytes(envelope.sealed));
  return JSON.parse(decoder.decode(opened));
}

function startForm(input) {
  const names = input.contestants;
  const profiles = input.players;
  const roster = input.originalDraft;
  const contestants = new Map(roster.map(({ id, slots }) => [id, slots]));
  const playerList = Object.entries(profiles).map(([id, player]) => ({
    id, player, words: keyOf([player.name, player.team, player.position, id].filter(Boolean).join(" ")),
  })).sort((a,b) => a.player.name.localeCompare(b.player.name,"en-CA"));
  const playerLabel = id => profiles[id]?.name ?? `NHL #${id}`;
  const owner = element("contestants");
  for (const { id } of roster) owner.add(new Option(`${names[id]} · ${id}`, id));
  function showRoster() {
    element("roster-table").replaceChildren(table(`Drafted roster · ${owner.value}`,
      ["Round", "Player", "NHL ID"], contestants.get(owner.value).map(({ playerId, draftRound }) =>
        [draftRound, playerLabel(playerId), playerId])));
  }
  owner.addEventListener("change", showRoster);
  showRoster();
  const search = element("player-search");
  search.addEventListener("input", () => {
    const tokens = keyOf(search.value).split(/\s+/).filter(Boolean);
    const matches = tokens.length ? playerList.filter(entry => tokens.every(token => entry.words.includes(token))) : [];
    const result = element("player-results");
    result.replaceChildren();
    if (matches.length) {
      result.append(table("NHL player search", ["Player", "Team", "Position", "NHL ID"],
        matches.slice(0, 30).map(({id,player}) => [player.name, player.team, player.position, id])));
      if (matches.length > 30) result.append(node("p","Refine the search to see more matches."));
    } else if(tokens.length) result.append(node("p","No verified player matched."));
  });

  async function csvFromFile() {
    const file = element("csv-file").files[0];
    if (!file) throw new Error("Choose a Tally submissions export or roster CSV.");
    if (file.size > 128000) throw new Error("Export only the approved submissions for this batch.");
    return normalizeRosterCsv(await file.text(), input.start);
  }
  element("download-csv").addEventListener("click", async () => {
    const error = element("upload-error");
    error.textContent = "";
    try {
      download("batspool-roster-changes.csv", await csvFromFile(), "text/csv;charset=utf-8");
    } catch (issue) {
      error.textContent = issue.message;
    }
  });

  let key;
  element("upload-form").addEventListener("submit", async event => {
    event.preventDefault();
    const error = element("upload-error");
    error.textContent = "";
    try {
      const csv = await csvFromFile();
      const nextKey = base64(crypto.getRandomValues(new Uint8Array(32)));
      element("roster-packet").value = await encryptCsv(csv, input.publicKey, nextKey);
      key = nextKey;
      element("packet-result").hidden = false;
      element("upload-status").textContent = "Encrypted packet ready for the private review.";
    } catch (issue) {
      error.textContent = issue.message;
    }
  });
  element("save-key").addEventListener("click", () => download("batspool-roster-review-key.txt", key, "text/plain"));
  async function copy(field) {
    const value = element(field);
    try {
      await navigator.clipboard.writeText(value.value);
      element("upload-status").textContent = "Copied.";
    } catch {
      value.select();
    }
  }
  element("copy-packet").addEventListener("click", () => copy("roster-packet"));
  element("copy-approval").addEventListener("click", () => copy("approval-code"));

  element("review-form").addEventListener("submit", async event => {
    event.preventDefault();
    const error = element("review-error");
    error.textContent = "";
    element("review-result").hidden = true;
    try {
      const [reportFile, keyFile] = [element("review-report").files[0], element("review-key").files[0]];
      if (reportFile.size > 100000 || keyFile.size > 1000) throw new Error("Choose the encrypted review JSON and its private key.");
      const report = await openReview(JSON.parse(await reportFile.text()), await keyFile.text());
      element("review-meta").textContent = `${report.batchId} · effective ${report.effectiveDate} · points through ${report.through} · ${report.status}`;
      element("review-tables").replaceChildren(
        table("Substitutions", ["Contestant", "Outgoing", "Incoming"], report.changes.map(change =>
          [names[change.contestantId], playerLabel(change.removePlayerId), playerLabel(change.addPlayerId)])),
        table("Standings comparison", ["Contestant", "Original points", "Revised points", "Point change", "Original rank", "Revised rank"],
          report.comparison.map(row => [names[row.contestantId], ...row.points, row.pointsChange, ...row.rank])),
      );
      element("approval-code").value = report.reviewDigest;
      element("review-result").hidden = false;
    } catch {
      error.textContent = "Could not open this review. Use the JSON artifact and the key from the same upload packet.";
    }
  });
  element("ready").hidden = true;
}

try {
  const response = await fetch("./input.json", { cache: "no-store" });
  if (!response.ok) throw new Error("Unable to load the protected roster input.");
  startForm(await response.json());
} catch {
  element("ready").textContent = "The roster form could not load. Refresh the dashboard and try again.";
  for (const form of document.forms) form.hidden = true;
}
