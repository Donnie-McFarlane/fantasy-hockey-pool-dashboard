import assert from "node:assert/strict";
import test from "node:test";
import { webcrypto } from "node:crypto";
import { createUploadKeys, openPacket, sealReview } from "../scripts/roster_packet.mjs";
import { normalizeRosterCsv, outputHeader } from "../roster_form/tally_csv.mjs";

const fields = "Submission ID,Respondent ID,Effective date,Contestant ID,Outgoing NHL player ID,Incoming NHL player ID,Additional replacements";
const opener = "2026-09-29";
const encoder = new TextEncoder();

test("Tally export with multiline replacements becomes one dated CSV batch", () => {
  const input = "\ufeff" + fields + '\r\nabc,xyz,2026-11-14,pool-01,9000001,9000002,"pool-02,9000002,9000001\r\npool-03,9000003,9000004"\r\n';
  const expected = outputHeader + "\r\npool-01,9000001,9000002,2026-11-14\r\npool-02,9000002,9000001,2026-11-14\r\npool-03,9000003,9000004,2026-11-14\r\n";
  assert.equal(normalizeRosterCsv(input, opener), expected);
  assert.equal(normalizeRosterCsv(expected, opener), expected);
  assert.throws(() => normalizeRosterCsv(input + "def,xyz,,pool-04,9000005,9000006,", opener), /same effective date/);
  assert.match(normalizeRosterCsv(fields + "\nabc,xyz,,pool-01,1,2,", opener), /pool-01,1,2,2026-09-29/);
});

test("browser Web Crypto and protected packet encryption interoperate", async () => {
  const { subtle } = webcrypto;
  const keys = createUploadKeys();
  const csv = outputHeader + "\r\npool-01,1,3,2026-09-29\r\n";
  const reviewKey = webcrypto.getRandomValues(new Uint8Array(32));
  const review64 = Buffer.from(reviewKey).toString("base64");
  const uploadKey = await subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const publicKey = await subtle.importKey("spki", Buffer.from(keys.publicKey, "base64"),
    { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
  const wrapped = await subtle.encrypt("RSA-OAEP", publicKey, await subtle.exportKey("raw", uploadKey));
  const iv = webcrypto.getRandomValues(new Uint8Array(12));
  const encrypted = await subtle.encrypt({ name: "AES-GCM", iv, additionalData: encoder.encode("batspool-roster-upload-v1") },
    uploadKey, encoder.encode(JSON.stringify({ csv, reviewKey: review64 })));
  const packet = [wrapped, iv, encrypted].map(value => Buffer.from(value).toString("base64")).join(".");
  assert.deepEqual(openPacket(keys.privateKey, packet), { csv, reviewKey: review64 });
  assert.throws(() => openPacket(keys.privateKey, packet.replace(/\.([^.]*)$/, (_, last) =>
    "." + (last[0] === "A" ? "B" : "A") + last.slice(1))));
  const report = { points: [1, 3] };
  const envelope = sealReview(review64, report);
  const key = await subtle.importKey("raw", reviewKey, "AES-GCM", false, ["decrypt"]);
  const data = await subtle.decrypt({ name: "AES-GCM", iv: Buffer.from(envelope.nonce, "base64"),
    additionalData: encoder.encode("batspool-roster-review-v1") }, key, Buffer.from(envelope.sealed, "base64"));
  assert.deepEqual(JSON.parse(new TextDecoder().decode(data)), report);
});
