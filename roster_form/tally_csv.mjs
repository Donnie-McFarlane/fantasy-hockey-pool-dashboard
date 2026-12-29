export const outputHeader = "contestant_id,remove_player_id,add_player_id,effective_date";
const fields = ["Contestant ID", "Outgoing NHL player ID", "Incoming NHL player ID", "Effective date", "Additional replacements"];

function parseCsv(file) {
  const text = file.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  const rows = [];
  let row = [], value = "", quoted = false, endedQuote = false;
  for (let index = 0; index <= text.length; index++) {
    const char = text[index] ?? "\n";
    if (quoted) {
      if (char === '"' && text[index+1] === '"') {
        value += '"';
        index++;
      } else if (char === '"') {
        quoted = false;
        endedQuote = true;
      } else value += char;
    } else if (char === "," || char === "\n") {
      row.push(value);
      value = "";
      endedQuote = false;
      if (char === "\n") {
        if (row.some(cell => cell.trim())) rows.push(row);
        row = [];
      }
    } else if (char === '"' && !value && !endedQuote) {
      quoted = true;
    } else {
      if (endedQuote || char === '"') throw new Error("The CSV contains an invalid quoted field.");
      value += char;
    }
  }
  if (quoted) throw new Error("The CSV ends inside a quoted field.");
  return rows;
}

function dateValue(value, opener) {
  const raw = value.trim();
  if (!raw) return opener;
  const display = raw.match(/^(\d{4})[/-](\d{2})[/-](\d{2})$/);
  if (display) return display.slice(1).join("-");
  const monthFirst = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (monthFirst) return [monthFirst[3],monthFirst[1].padStart(2,"0"),monthFirst[2].padStart(2,"0")].join("-");
  throw new Error("Use the effective date exported by Tally, in YYYY-MM-DD format.");
}

export function normalizeRosterCsv(text, opener) {
  const [header, ...rows] = parseCsv(text);
  if (!header || !rows.length) throw new Error("The CSV contains no submissions.");
  const names = header.map(cell => cell.trim());
  const exact = names.join(",") === outputHeader;
  const columns = fields.map(field => names.indexOf(field));
  if (!exact && columns.some((column, i) => column < 0 || names.lastIndexOf(fields[i]) !== column)) {
    throw new Error("Choose the Tally submissions export or the roster CSV generated here.");
  }
  const changes = [];
  const add = (values, date, row) => {
    const [contestant, outgoing, incoming] = values.map(value => value.trim());
    if (values.length !== 3 || !/^pool-(?:0[1-9]|1[01])$/.test(contestant ?? "") ||
      !/^[1-9][0-9]{0,15}$/.test(outgoing ?? "") || !/^[1-9][0-9]{0,15}$/.test(incoming ?? "")) {
      throw new Error(`CSV row ${row} needs a valid contestant ID and two numeric NHL IDs.`);
    }
    changes.push([contestant, outgoing, incoming, date]);
  };
  for (const [index, row] of rows.entries()) {
    if (row.length !== names.length) throw new Error(`CSV row ${index+2} has the wrong number of columns.`);
    const [contestant, outgoing, incoming, effective, extra] = exact ? row : columns.map(column => row[column]);
    const date = dateValue(effective, opener);
    add([contestant, outgoing, incoming], date, index+2);
    for (const line of extra?.split("\n") ?? []) if (line.trim()) add(line.split(","), date, index+2);
  }
  if (new Set(changes.map(row => row[3])).size !== 1) throw new Error("All submissions in the batch need the same effective date.");
  if (changes.length > 132) throw new Error("The batch exceeds the pool's 132 roster slots.");
  return [outputHeader, ...changes.map(values => values.join(","))].join("\r\n") + "\r\n";
}
