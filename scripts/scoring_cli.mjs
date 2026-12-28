import { readFileSync } from "node:fs";
import { scoreSeason } from "./scoring.mjs";

const { scoring, rosters } = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(scoreSeason(scoring, rosters)));
