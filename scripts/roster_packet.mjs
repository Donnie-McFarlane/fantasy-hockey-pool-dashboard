/** Seal workflow inputs and review artifacts without publishing raw roster changes. */
import { constants, createCipheriv, createDecipheriv, generateKeyPairSync, privateDecrypt, randomBytes } from "node:crypto";
import { readFileSync, renameSync, writeFileSync } from "node:fs";

const maxPacketLength = 28000;
const uploadContext = Buffer.from("batspool-roster-upload-v1");
const reviewContext = Buffer.from("batspool-roster-review-v1");

function bytes(base64) {
  if (typeof base64 !== "string" || !/^[A-Za-z0-9+/]+={0,2}$/.test(base64)) throw new Error("Invalid encrypted roster encoding.");
  const result = Buffer.from(base64, "base64");
  if (result.toString("base64") !== base64) throw new Error("Invalid encrypted roster encoding.");
  return result;
}

export function createUploadKeys() {
  const pair = generateKeyPairSync("rsa", {
    modulusLength: 3072,
    publicKeyEncoding: { type: "spki", format: "der" },
    privateKeyEncoding: { type: "pkcs8", format: "pem" },
  });
  return { privateKey: pair.privateKey, publicKey: pair.publicKey.toString("base64") };
}

export function openPacket(privateKey, packet) {
  if (typeof packet !== "string" || packet.length > maxPacketLength) throw new Error("Invalid encrypted roster upload size.");
  const parts = packet.trim().split(".");
  if (parts.length !== 3) throw new Error("Paste the encrypted upload packet from the roster form.");
  const [wrappedKey, nonce, sealed] = parts.map(bytes);
  if (wrappedKey.length !== 384 || nonce.length !== 12 || sealed.length <= 16) throw new Error("Invalid encrypted roster upload fields.");
  const key = privateDecrypt({ key: privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: "sha256" }, wrappedKey);
  if (key.length !== 32) throw new Error("Invalid roster upload key.");
  const read = createDecipheriv("aes-256-gcm", key, nonce);
  read.setAAD(uploadContext);
  read.setAuthTag(sealed.subarray(-16));
  const plaintext = Buffer.concat([read.update(sealed.subarray(0, -16)), read.final()]);
  const request = JSON.parse(plaintext.toString("utf8"));
  if (typeof request.csv !== "string" || bytes(request.reviewKey).length !== 32) throw new Error("Invalid roster upload data.");
  return request;
}

export function sealReview(reviewKey, report) {
  const nonce = randomBytes(12);
  const key = bytes(reviewKey);
  if (key.length !== 32) throw new Error("Invalid roster review key.");
  const cipher = createCipheriv("aes-256-gcm", key, nonce);
  cipher.setAAD(reviewContext);
  const sealed = Buffer.concat([cipher.update(JSON.stringify(report)), cipher.final(), cipher.getAuthTag()]);
  return { version: 1, nonce: nonce.toString("base64"), sealed: sealed.toString("base64") };
}

function load(path) {
  return JSON.parse(readFileSync(path, "utf8"));
}

function save(path, data) {
  writeFileSync(path, JSON.stringify(data), { mode: 0o600, flag: "wx" });
}

if (process.argv[1] && new URL(import.meta.url).pathname === process.argv[1]) {
  const [action, input, output, source] = process.argv.slice(2);
  try {
    switch (action) {
      case "initialize": {
        const pool = load(input);
        if (!pool.rosterUploadKey) {
          pool.rosterUploadKey = createUploadKeys();
          save(input + ".upload-key", pool);
          renameSync(input + ".upload-key", input);
        }
        break;
      }
      case "open": {
        const pool = load(input);
        const event = load(process.env.GITHUB_EVENT_PATH);
        const request = openPacket(pool.rosterUploadKey.privateKey, event.inputs.roster_packet);
        save(output, request);
        break;
      }
      case "seal-review":
        save(output, sealReview(load(input).reviewKey, load(source)));
        break;
      default:
        throw new Error("Unknown roster packet operation.");
    }
  } catch {
    // Cryptographic errors and parser exceptions may contain request data.
    console.error("The protected roster packet operation failed. Check the files or generate a fresh upload packet.");
    process.exitCode = 1;
  }
}
