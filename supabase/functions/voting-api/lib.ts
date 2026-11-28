// supabase/functions/voting-api/lib.ts
// Pure helper functions for the voting server: cryptography, validation, session tokens.
// Nothing in this file touches the network or the database, so it can be tested on its own.
//
// HOW THE ANONYMOUS BALLOT TOKEN WORKS (RSA blind signatures, one key per municipality AND ballot):
//   1. The voter's browser invents a random 32-byte token for each ballot and "blinds" it.
//   2. The server checks who the voter is, then signs the blinded value with the key that belongs to
//      THAT voter's municipality and THAT ballot. The server never sees the real token.
//   3. The browser removes the blinding and holds a signed token that proves "a registered voter of
//      municipality X was allowed one vote on ballot Y", without saying which voter.
//   4. At voting time the server only needs to find out which key verifies the signature.

export class HttpError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const encoder = new TextEncoder();

// ----------------------------------------------------------------------------- bytes and numbers

export function hexToBytes(hex: string): Uint8Array {
  const clean = hex.startsWith("0x") ? hex.slice(2) : hex;
  if (clean.length % 2 !== 0 || !/^[0-9a-fA-F]*$/.test(clean)) {
    throw new HttpError(400, "Malformed hex value.");
  }
  const out = new Uint8Array(clean.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export function bytesToHex(bytes: Uint8Array): string {
  let hex = "";
  for (const b of bytes) hex += b.toString(16).padStart(2, "0");
  return hex;
}

export function bytesToBigInt(bytes: Uint8Array): bigint {
  const hex = bytesToHex(bytes);
  return BigInt("0x" + (hex === "" ? "0" : hex));
}

export function concatBytes(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((sum, p) => sum + p.length, 0));
  let offset = 0;
  for (const p of parts) {
    out.set(p, offset);
    offset += p.length;
  }
  return out;
}

/** Parses a hex string (no 0x needed, up to about 4000 bits) into a bigint. */
export function parseBigHex(value: unknown, label: string): bigint {
  const text = String(value ?? "");
  if (!/^[0-9a-fA-F]{1,1100}$/.test(text)) throw new HttpError(400, `${label} is not valid hex.`);
  return BigInt("0x" + text);
}

/** Square-and-multiply modular exponentiation: base^exp mod modulus. */
export function modPow(base: bigint, exp: bigint, modulus: bigint): bigint {
  let result = 1n;
  let b = base % modulus;
  let e = exp;
  while (e > 0n) {
    if (e & 1n) result = (result * b) % modulus;
    b = (b * b) % modulus;
    e >>= 1n;
  }
  return result;
}

function base64urlToBytes(text: string): Uint8Array {
  const padded = text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (c) => c.charCodeAt(0));
}

function bytesToBase64url(bytes: Uint8Array): string {
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

// ----------------------------------------------------------------------------- ballots

export const BALLOT_NAMES = ["provincial", "national"];

/** "provincial" -> 0, "national" -> 1. Must match the smart contract constants. */
export function ballotIndex(name: unknown): number {
  const index = BALLOT_NAMES.indexOf(String(name));
  if (index < 0) throw new HttpError(400, "Ballot must be provincial or national.");
  return index;
}

export const CHOICE_SPOIL = 254;
export const CHOICE_NO_VOTE = 255;

/** A choice is a party number below partyCount, or 254 (spoil), or 255 (no vote in protest). */
export function validateChoice(choice: unknown, partyCount: number): number {
  const value = Number(choice);
  if (!Number.isInteger(value)) throw new HttpError(400, "The choice is not a valid number.");
  if (value === CHOICE_SPOIL || value === CHOICE_NO_VOTE) return value;
  if (value >= 0 && value < partyCount) return value;
  throw new HttpError(422, "That party is not on the ballot.");
}

/** Optional protest comment: trimmed, control characters removed, at most 280 characters. */
export function cleanComment(input: unknown): string | null {
  if (input === undefined || input === null) return null;
  const text = String(input).replace(/[\u0000-\u001F\u007F]+/g, " ").replace(/\s+/g, " ").trim();
  if (text === "") return null;
  return text.slice(0, 280);
}

// ----------------------------------------------------------------------------- blind signatures

/**
 * Full-domain hash of (ballot, token): stretches SHA-256 across the whole RSA modulus size.
 * MUST be byte-for-byte identical to the browser version in voter-app/src/lib/blindSignature.js.
 */
export async function fullDomainHash(ballot: number, tokenHex: string, n: bigint): Promise<bigint> {
  const tokenBytes = hexToBytes(tokenHex);
  const blocks: Uint8Array[] = [];
  for (let counter = 0; counter < 9; counter++) {
    const input = concatBytes(
      encoder.encode("SAVOTE-FDH-v2"),
      Uint8Array.of(ballot),
      Uint8Array.of(counter),
      tokenBytes,
    );
    blocks.push(new Uint8Array(await crypto.subtle.digest("SHA-256", input)));
  }
  return bytesToBigInt(concatBytes(...blocks)) % n;
}

/** Signs a blinded value. The server cannot read the token hidden inside it. */
export function blindSign(blinded: bigint, d: bigint, n: bigint): bigint {
  if (blinded <= 1n || blinded >= n) throw new HttpError(400, "The blinded value is out of range.");
  return modPow(blinded, d, n);
}

/** True when `signature` is a valid signature by this key over the (ballot, token) pair. */
export async function verifyTokenSignature(
  ballot: number, tokenHex: string, signature: bigint, e: bigint, n: bigint,
): Promise<boolean> {
  if (signature <= 1n || signature >= n) return false;
  return modPow(signature, e, n) === (await fullDomainHash(ballot, tokenHex, n));
}

/** The vote is "signed with the token": an HMAC keyed by the secret token over ballot and choice. */
export async function verifyVoteSignature(
  tokenHex: string, ballot: number, choice: number, signatureHex: string,
): Promise<boolean> {
  const key = await crypto.subtle.importKey(
    "raw", hexToBytes(tokenHex), { name: "HMAC", hash: "SHA-256" }, false, ["verify"],
  );
  return crypto.subtle.verify(
    "HMAC", key, hexToBytes(signatureHex), encoder.encode(`SAVOTE|v2|${ballot}|${choice}`),
  );
}

/** Creates a new RSA-2048 signing key. WebCrypto does the slow prime search natively. */
export async function generateRsaKey(): Promise<{ n: string; e: string; d: string }> {
  const pair = await crypto.subtle.generateKey(
    { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["sign", "verify"],
  );
  const jwk = await crypto.subtle.exportKey("jwk", pair.privateKey);
  const toHex = (b64: string | undefined) => bytesToHex(base64urlToBytes(String(b64)));
  return { n: toHex(jwk.n), e: toHex(jwk.e), d: toHex(jwk.d) };
}

// ----------------------------------------------------------------------------- private key protection

async function aesKey(secret: string): Promise<CryptoKey> {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(secret));
  return crypto.subtle.importKey("raw", digest, { name: "AES-GCM" }, false, ["encrypt", "decrypt"]);
}

/** Encrypts a hex string for storage in the database. Result looks like "iv:ciphertext". */
export async function encryptHex(secret: string, plainHex: string): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const cipher = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aesKey(secret), hexToBytes(plainHex));
  return bytesToHex(iv) + ":" + bytesToHex(new Uint8Array(cipher));
}

export async function decryptHex(secret: string, packed: string): Promise<string> {
  const [ivHex, cipherHex] = packed.split(":");
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: hexToBytes(ivHex) }, await aesKey(secret), hexToBytes(cipherHex),
  );
  return bytesToHex(new Uint8Array(plain));
}

// ----------------------------------------------------------------------------- session tokens

async function hmacKey(secret: string, usage: "sign" | "verify"): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [usage]);
}

/** A short-lived signed note saying "this person passed the ID and face check". */
export async function signSession(secret: string, payload: Record<string, unknown>): Promise<string> {
  const body = bytesToBase64url(encoder.encode(JSON.stringify(payload)));
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(secret, "sign"), encoder.encode(body)));
  return body + "." + bytesToBase64url(mac);
}

// deno-lint-ignore no-explicit-any
export async function verifySession(secret: string, token: unknown): Promise<Record<string, any>> {
  const parts = String(token ?? "").split(".");
  if (parts.length !== 2) throw new HttpError(401, "Your session is not valid. Please verify again.");
  const ok = await crypto.subtle.verify(
    "HMAC", await hmacKey(secret, "verify"), base64urlToBytes(parts[1]), encoder.encode(parts[0]),
  );
  if (!ok) throw new HttpError(401, "Your session is not valid. Please verify again.");
  const payload = JSON.parse(new TextDecoder().decode(base64urlToBytes(parts[0])));
  if (typeof payload.exp !== "number" || payload.exp < Date.now()) {
    throw new HttpError(401, "Your session has expired. Please verify again.");
  }
  return payload;
}

// ----------------------------------------------------------------------------- South African ID and face check

export function validateSouthAfricanId(id: string): { valid: boolean; reason?: string } {
  if (!/^\d{13}$/.test(id)) return { valid: false, reason: "An ID number must be exactly 13 digits." };

  const yy = Number(id.slice(0, 2));
  const month = Number(id.slice(2, 4));
  const day = Number(id.slice(4, 6));
  const now = new Date();
  let year = 2000 + yy;
  if (new Date(Date.UTC(year, month - 1, day)) > now) year = 1900 + yy;
  const birth = new Date(Date.UTC(year, month - 1, day));
  const real = birth.getUTCFullYear() === year && birth.getUTCMonth() === month - 1 && birth.getUTCDate() === day;
  if (!real) return { valid: false, reason: "The date of birth inside this ID number is not a real date." };

  if (id[10] !== "0" && id[10] !== "1") return { valid: false, reason: "The citizenship digit of this ID number is invalid." };

  let sum = 0;
  for (let i = 0; i < 13; i++) {
    let digit = Number(id[i]);
    if ((12 - i) % 2 === 1) {
      digit *= 2;
      if (digit > 9) digit -= 9;
    }
    sum += digit;
  }
  if (sum % 10 !== 0) return { valid: false, reason: "This ID number fails the checksum test. Check for a typing mistake." };

  let age = now.getUTCFullYear() - year;
  const birthdayPassed = now.getUTCMonth() > month - 1 || (now.getUTCMonth() === month - 1 && now.getUTCDate() >= day);
  if (!birthdayPassed) age -= 1;
  if (age < 18) return { valid: false, reason: "Voters must be 18 or older." };
  return { valid: true };
}

/** DUMMY facial check. A real system would call a certified liveness and face-matching service. */
export async function mockBiometricCheck(
  faceImageBase64: string, forceFail: boolean,
): Promise<{ passed: boolean; reason: string; score: number }> {
  if (forceFail) return { passed: false, score: 0.31, reason: "Face did not match the Home Affairs photo (simulated failure)." };
  let bytes: Uint8Array;
  try {
    bytes = Uint8Array.from(atob(faceImageBase64.replace(/^data:image\/\w+;base64,/, "")), (c) => c.charCodeAt(0));
  } catch {
    return { passed: false, score: 0, reason: "The camera image could not be read. Please try again." };
  }
  if (bytes.length < 1500) return { passed: false, score: 0, reason: "No face detected in the camera frame. Please try again." };
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const score = 0.9 + (digest[0] / 255) * 0.09;
  return { passed: score >= 0.85, score, reason: "ok" };
}
