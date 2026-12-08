// supabase/functions/voting-api/index.ts  (VERSION 2)
//
// NOTE: Supabase Edge Functions run on Deno (TypeScript), not Node.js.
//
// VERSION 3 adds: voting hours (open/closed, enforced here on the server), attempted-fraud recording,
// GET /status (public countdown data), GET /ping (keeps the free database awake) and POST /fraud-address.
//
// Routes (the voter's two ballots, provincial then national, travel together):
//   POST /voting-api/identify       ID + face check. Returns the voter's area and the signing keys for it.
//   POST /voting-api/issue-tokens   Blind-signs one token per ballot (one set per voter per round).
//   POST /voting-api/cast           Verifies both tokens, then writes BOTH ballots in ONE blockchain transaction.
//
// WHY IDENTITY AND BALLOT STAY SEPARATE:
//   /identify and /issue-tokens know WHO the voter is, but only ever see blinded values, so they cannot
//   know the real tokens. /cast sees the real tokens and the choices, but has no idea who the voter is.
//   The signing key itself proves which municipality and ballot a token belongs to.
//
// PROTOTYPE LIMITS: if one operator logs IP addresses and timestamps for both steps, they could still
// correlate them. See the README for production hardening.

import { createClient } from "npm:@supabase/supabase-js@2";
import { ethers } from "npm:ethers@6";
import {
  ballotIndex,
  blindSign,
  BALLOT_NAMES,
  CHOICE_NO_VOTE,
  cleanComment,
  commentPrivacyRisk,
  commentProblem,
  decryptHex,
  encryptHex,
  generateRsaKey,
  HttpError,
  mockBiometricCheck,
  parseBigHex,
  signSession,
  validateChoice,
  validateSouthAfricanId,
  verifySession,
  verifyTokenSignature,
  verifyVoteSignature,
} from "./lib.ts";
import { MUNICIPALITIES } from "./geography.ts";
import { computeVotingStatus, mayFinish, mayStart, publicStatus } from "./votingwindow.ts";
import { ALLOWED_MODES, parseAdminMessage, presetPlan, validateWindows } from "./admin.ts";
import type { VotingConfig, VotingStatus, VotingWindow } from "./votingwindow.ts";

// ----------------------------------------------------------------------------- HTTP helpers

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*", // Prototype only. In production, set your Vercel domain.
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS_HEADERS, "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

async function readJson(req: Request): Promise<Record<string, unknown>> {
  try {
    const parsed = await req.json();
    if (parsed === null || typeof parsed !== "object") throw new Error("not an object");
    return parsed as Record<string, unknown>;
  } catch {
    throw new HttpError(400, "Request body must be valid JSON.");
  }
}

function secret(name: string): string {
  const value = Deno.env.get(name);
  if (!value) throw new HttpError(500, `Server is missing the secret ${name}.`);
  return value;
}

// ----------------------------------------------------------------------------- clients

function getSupabase() {
  return createClient(secret("SUPABASE_URL"), secret("SUPABASE_SERVICE_ROLE_KEY"), {
    auth: { persistSession: false },
  });
}
type Db = ReturnType<typeof getSupabase>;

const CONTRACT_ABI = [
  "function owner() view returns (address)",
  "function electionOpen() view returns (bool)",
  "function partyCount() view returns (uint8)",
  "function currentRound(uint8 ballot, uint16 municipalityId) view returns (uint8)",
  "function tokenUsed(bytes32) view returns (bool)",
  "function castVotes((bytes32 token, uint8 ballot, uint16 municipalityId, uint8 choice)[] votes)",
  "error NotRelayer()",
  "error ElectionNotOpen()",
  "error InvalidBallot()",
  "error InvalidArea()",
  "error InvalidChoice()",
  "error InvalidToken()",
  "error TokenAlreadyUsed()",
  "error EmptyBatch()",
];

function getChain() {
  const chainId = Number(Deno.env.get("CHAIN_ID") ?? "11155111");
  const provider = new ethers.JsonRpcProvider(secret("RPC_URL"), chainId, { staticNetwork: true });
  let privateKey = secret("RELAYER_PRIVATE_KEY");
  if (!privateKey.startsWith("0x")) privateKey = "0x" + privateKey;
  const wallet = new ethers.Wallet(privateKey, provider);
  const contract = new ethers.Contract(secret("CONTRACT_ADDRESS"), CONTRACT_ABI, wallet);
  return { provider, contract };
}

/** Public RPCs sometimes under-estimate the priority fee. MIN_PRIORITY_GWEI sets a safe floor. */
async function feeOverrides(provider: ethers.JsonRpcProvider) {
  const fee = await provider.getFeeData();
  const minTip = ethers.parseUnits(Deno.env.get("MIN_PRIORITY_GWEI") ?? "2", "gwei");
  const tip = fee.maxPriorityFeePerGas && fee.maxPriorityFeePerGas > minTip ? fee.maxPriorityFeePerGas : minTip;
  const base = fee.maxFeePerGas ?? tip * 2n;
  const maxFee = base > tip * 2n ? base : tip * 2n;
  return { maxPriorityFeePerGas: tip, maxFeePerGas: maxFee };
}

// ----------------------------------------------------------------------------- signing keys

interface KeyRow {
  n: string;
  e: string;
  d_enc: string;
}

/**
 * Finds the signing key for (municipality, ballot, round). When `create` is true and none exists yet,
 * a new RSA key is made, its private half is encrypted, and it is stored. Two requests that race to
 * create the same key both end up using whichever one was stored first.
 */
async function getKeyRow(db: Db, label: string, ballot: number, round: number, create: boolean): Promise<KeyRow> {
  const lookup = () =>
    db.from("signing_keys").select("n, e, d_enc")
      .eq("municipality", label).eq("ballot_type", ballot).eq("key_version", round).maybeSingle();

  let found = await lookup();
  if (found.error) throw new HttpError(500, `Key lookup failed: ${found.error.message}`);

  if (!found.data) {
    if (!create) throw new HttpError(403, "No signing key exists for this area, so this token cannot be valid.");
    const fresh = await generateRsaKey();
    const insert = await db.from("signing_keys").upsert(
      {
        municipality: label,
        ballot_type: ballot,
        key_version: round,
        n: fresh.n,
        e: fresh.e,
        d_enc: await encryptHex(secret("KEY_ENCRYPTION_SECRET"), fresh.d),
      },
      { onConflict: "municipality,ballot_type,key_version", ignoreDuplicates: true },
    );
    if (insert.error) throw new HttpError(500, `Could not store the signing key: ${insert.error.message}`);
    found = await lookup();
    if (found.error || !found.data) throw new HttpError(500, "Could not create the signing key.");
  }
  return found.data as KeyRow;
}

function findMunicipality(label: unknown) {
  const municipality = MUNICIPALITIES.find((m) => m.label === String(label ?? ""));
  if (!municipality) throw new HttpError(400, "That municipality is not recognised.");
  return municipality;
}

// ----------------------------------------------------------------------------- voting hours

/** Reads the voting-hours row and works out open/closed using the SERVER clock. */
async function getVotingStatus(db: Db): Promise<VotingStatus> {
  const found = await db.from("voting_config")
    .select("mode, open_at, close_at, cycle_start, open_minutes, closed_minutes, warn_minutes, grace_minutes")
    .eq("id", 1).maybeSingle();
  if (found.error || !found.data) {
    console.error("voting_config problem:", found.error?.message ?? "no row");
    throw new HttpError(500, "Voting hours are not set up yet. The administrator must run v3_1_install.sql.");
  }
  const config = found.data as VotingConfig;
  let windows: VotingWindow[] = [];
  if (config.mode === "windows") {
    const listed = await db.from("voting_windows").select("kind, open_at, close_at").order("open_at");
    if (listed.error) {
      console.error("voting_windows problem:", listed.error.message);
      throw new HttpError(500, "Voting windows are not set up yet. The administrator must run v3_3_special_votes.sql.");
    }
    windows = (listed.data ?? []) as VotingWindow[];
  }
  return computeVotingStatus(config, Date.now(), windows);
}

function closedMessage(status: VotingStatus): string {
  if (status.final) return "Voting has closed. No more votes can be cast.";
  if (status.started && status.nextChange === "opens") return "Voting is paused right now. Please come back when voting opens again.";
  if (status.nextChange === "opens") return "Voting is closed right now. Please come back when voting opens.";
  return "Voting is closed right now.";
}

// ----------------------------------------------------------------------------- attempted fraud

/** A station name from the voting-station link (?station=...). Letters, digits, space, dash and underscore only. */
function cleanStation(value: unknown): string {
  const text = String(value ?? "").replace(/[^A-Za-z0-9 _-]/g, "").trim().slice(0, 40);
  return text || "Test station 1";
}

/**
 * Someone presented an ID that the voters' roll marks as DECEASED or FOREIGN NATIONAL.
 * We keep a private record (ID, station, time, photo) for the IEC to follow up, and refuse the vote.
 * This is a FLAG for review, not a finding of guilt: the roll can be wrong, and numbers get mistyped.
 */
async function recordFraudAttempt(
  db: Db,
  person: { id_number: string; full_name: string | null; province: string; municipality: string; voter_status: string },
  body: Record<string, unknown>,
): Promise<never> {
  const category = person.voter_status === "deceased" ? "deceased" : "foreign_national";
  const station = cleanStation(body.station);

  // The picture from the face scan (a JPEG, sent as base64). Saved in a PRIVATE storage bucket.
  let photoPath: string | null = null;
  const image = String(body.faceImage ?? "").replace(/^data:image\/\w+;base64,/, "");
  if (image.length > 1000 && image.length < 600_000) {
    try {
      const bytes = Uint8Array.from(atob(image), (c) => c.charCodeAt(0));
      const day = new Date().toISOString().slice(0, 10);
      const path = `${day}/${person.id_number}_${Date.now()}.jpg`;
      const uploaded = await db.storage.from("fraud-evidence").upload(path, bytes, { contentType: "image/jpeg" });
      if (uploaded.error) console.error("Could not save the fraud photo:", uploaded.error.message);
      else photoPath = path;
    } catch (err) {
      console.error("Could not read the fraud photo:", (err as Error).message);
    }
  }

  const saved = await db.from("fraud_attempts").insert({
    id_number: person.id_number,
    full_name: person.full_name,
    category,
    province: person.province ?? "Unknown",
    municipality: person.municipality ?? "Unknown",
    station,
    photo_path: photoPath,
  }).select("id").single();

  const message = "This ID number cannot be used to vote. The attempt has been recorded and reported to the IEC for review.";
  if (saved.error || !saved.data) {
    console.error("Could not save the fraud attempt:", saved.error?.message);
    throw new HttpError(403, message, { fraud: true, category });
  }
  const reportToken = await signSession(secret("SESSION_SECRET"), {
    fraudCase: saved.data.id,
    exp: Date.now() + 15 * 60 * 1000,
  });
  throw new HttpError(403, message, { fraud: true, category, caseRef: saved.data.id, reportToken });
}

/** The person types a current address on the "attempt recorded" screen; we attach it to the record. */
async function fraudAddress(body: Record<string, unknown>) {
  const session = await verifySession(secret("SESSION_SECRET"), body.reportToken);
  if (typeof session.fraudCase !== "number") throw new HttpError(401, "This request is not valid.");
  // eslint-disable-next-line no-control-regex
  const address = String(body.address ?? "").replace(/[\u0000-\u001f]/g, " ").replace(/\s+/g, " ").trim();
  if (address.length < 5) throw new HttpError(400, "Please enter your full current address.");
  if (address.length > 300) throw new HttpError(400, "That address is too long. Please keep it under 300 characters.");
  const db = getSupabase();
  const updated = await db.from("fraud_attempts")
    .update({ address, address_at: new Date().toISOString() }).eq("id", session.fraudCase);
  if (updated.error) throw new HttpError(500, `Could not save the address: ${updated.error.message}`);
  return { ok: true };
}

// ----------------------------------------------------------------------------- admin page (owner wallet signature)

async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function adminSnapshot(db: Db) {
  const config = await db.from("voting_config")
    .select("mode, open_at, close_at, cycle_start, open_minutes, closed_minutes, warn_minutes, grace_minutes").eq("id", 1).maybeSingle();
  const windows = await db.from("voting_windows").select("kind, open_at, close_at").order("open_at");
  const status = await getVotingStatus(db);
  return { config: config.data ?? null, windows: windows.data ?? [], status: publicStatus(status) };
}

/**
 * The admin page's one entry point. The page sends { message, signature }; the message is signed by the owner's wallet.
 * We recover the signer from the signature and accept it ONLY if it is the owner recorded in the voting contract.
 */
async function adminAction(body: Record<string, unknown>) {
  const message = String(body.message ?? "");
  const signature = String(body.signature ?? "");
  if (!message || !signature || message.length > 4000) throw new HttpError(400, "The signed admin message is missing.");

  let signer: string;
  try {
    signer = ethers.verifyMessage(message, signature);
  } catch {
    throw new HttpError(401, "The signature could not be read. Please sign again.");
  }
  const { contract } = getChain();
  const owner = String(await contract.owner());
  if (signer.toLowerCase() !== owner.toLowerCase()) {
    throw new HttpError(403, "This wallet is not the election owner, so it may not change the election.");
  }

  let request;
  try {
    request = parseAdminMessage(message, Date.now());
  } catch (err) {
    throw new HttpError(400, (err as Error).message);
  }

  const db = getSupabase();
  if (request.action === "get_config") return { ok: true, ...(await adminSnapshot(db)) };

  // Every change is written to the admin log first. A signed message can only be used ONCE (replay protection).
  const logged = await db.from("admin_log").insert({
    address: signer, action: request.action, details: request.payload, msg_hash: await sha256Hex(message),
  });
  if (logged.error) {
    if (logged.error.code === "23505") throw new HttpError(409, "This request was already used. Please press the button again.");
    console.error("admin_log problem:", logged.error.message);
    throw new HttpError(500, "The admin log is not set up yet. The administrator must run v3_5_status_board.sql.");
  }

  const fail = (what: string, message: string) => { console.error(what, message); throw new HttpError(500, `${what}: ${message}`); };

  if (request.action === "set_mode") {
    const mode = String(request.payload.mode ?? "");
    if (!ALLOWED_MODES.includes(mode)) throw new HttpError(400, "That voting mode is not allowed.");
    if (mode === "windows") {
      const count = await db.from("voting_windows").select("id", { count: "exact", head: true });
      if (!count.count) throw new HttpError(400, "Add at least one voting window first, then switch to the schedule.");
    }
    const updated = await db.from("voting_config").update({ mode, updated_at: new Date().toISOString() }).eq("id", 1);
    if (updated.error) fail("Could not change the voting mode", updated.error.message);
  } else if (request.action === "set_windows") {
    let windows;
    try {
      windows = validateWindows(request.payload.windows);
    } catch (err) {
      throw new HttpError(400, (err as Error).message);
    }
    const cleared = await db.from("voting_windows").delete().gt("id", 0);
    if (cleared.error) fail("Could not clear the old windows", cleared.error.message);
    if (windows.length) {
      const inserted = await db.from("voting_windows").insert(windows);
      if (inserted.error) fail("Could not save the windows", inserted.error.message);
    }
    const updated = await db.from("voting_config")
      .update({ mode: windows.length ? "windows" : "force_closed", updated_at: new Date().toISOString() }).eq("id", 1);
    if (updated.error) fail("Could not switch to the schedule", updated.error.message);
  } else if (request.action === "test_preset") {
    let plan;
    try {
      plan = presetPlan(String(request.payload.name ?? ""), Date.now());
    } catch (err) {
      throw new HttpError(400, (err as Error).message);
    }
    if (plan.kind === "cycle") {
      const updated = await db.from("voting_config").update({
        mode: "test_cycle", cycle_start: plan.cycle_start, open_minutes: plan.open_minutes, closed_minutes: plan.closed_minutes,
        warn_minutes: 15, grace_minutes: 5, updated_at: new Date().toISOString(),
      }).eq("id", 1);
      if (updated.error) fail("Could not start the test", updated.error.message);
    } else {
      const cleared = await db.from("voting_windows").delete().gt("id", 0);
      if (cleared.error) fail("Could not clear the old windows", cleared.error.message);
      const inserted = await db.from("voting_windows").insert(plan.windows);
      if (inserted.error) fail("Could not save the test windows", inserted.error.message);
      const updated = await db.from("voting_config")
        .update({ mode: "windows", warn_minutes: 15, grace_minutes: 5, updated_at: new Date().toISOString() }).eq("id", 1);
      if (updated.error) fail("Could not start the test", updated.error.message);
    }
  } else {
    throw new HttpError(400, "Unknown admin action.");
  }
  return { ok: true, ...(await adminSnapshot(db)) };
}

// ----------------------------------------------------------------------------- route: identify

async function identify(body: Record<string, unknown>) {
  const idNumber = String(body.idNumber ?? "").trim();
  const faceImage = String(body.faceImage ?? "");

  // 1. A structurally valid South African ID of an adult?
  const idCheck = validateSouthAfricanId(idNumber);
  if (!idCheck.valid) throw new HttpError(422, idCheck.reason ?? "Invalid ID number.");

  // 1b. Is voting open? (the server's clock decides; people can only START a vote while it is open)
  const db = getSupabase();
  const hours = await getVotingStatus(db);
  if (!mayStart(hours)) throw new HttpError(409, closedMessage(hours), { votingClosed: true });

  // 2. In the (mock) Home Affairs registry, with an area?
  const lookup = await db.from("mock_registry")
    .select("id_number, full_name, province, municipality, voter_status").eq("id_number", idNumber).maybeSingle();
  if (lookup.error) throw new HttpError(500, `Registry lookup failed: ${lookup.error.message}`);
  const person = lookup.data;
  if (!person) throw new HttpError(404, "This ID number was not found in the Home Affairs registry.");
  // 2b. Deceased or foreign-national ID: refuse, and keep a private record (photo, station, time) for the IEC.
  if (person.voter_status && person.voter_status !== "active") await recordFraudAttempt(db, person, body);

  // 2c. While SPECIAL votes are open, only voters with an approved special vote (the special_voters list) may start.
  //     Anyone else gets a polite refusal (this is not fraud). On election day this check does not apply.
  if (hours.kind === "special") {
    const approved = await db.from("special_voters").select("id_number").eq("id_number", idNumber).maybeSingle();
    if (approved.error) {
      console.error("special_voters problem:", approved.error.message);
      throw new HttpError(500, "The special-voters list is not set up yet. The administrator must run v3_4_special_voters.sql.");
    }
    if (!approved.data) {
      throw new HttpError(403, "This ID number is not approved for a special vote. Please vote on election day.", { notApprovedSpecial: true });
    }
  }
  if (!person.municipality) {
    throw new HttpError(422, "This registration has no municipality. Please use one of the version 2 test voters.");
  }
  const municipality = findMunicipality(person.municipality);

  // 3. Is the election open, set up, and which round is this voter's area in?
  const { contract } = getChain();
  if (!(await contract.electionOpen())) throw new HttpError(409, "The election is closed.");
  const rounds = [
    Number(await contract.currentRound(0, municipality.id)),
    Number(await contract.currentRound(1, municipality.id)),
  ];

  // 4. Has this voter already been given ballots for the current round?
  const issued = await db.from("token_issuance").select("ballot_type, round").eq("id_number", idNumber);
  if (issued.error) throw new HttpError(500, `Could not check earlier issuance: ${issued.error.message}`);
  const already = (issued.data ?? []).some((row) => row.round === rounds[row.ballot_type]);
  if (already) throw new HttpError(409, "Ballots have already been issued for this ID number.");

  // 5. Dummy biometric check
  const face = await mockBiometricCheck(faceImage, Deno.env.get("MOCK_BIOMETRIC_FAIL") === "true");
  if (!face.passed) throw new HttpError(401, face.reason);

  // 6. The signing keys for this voter's municipality (public halves only)
  const provincialKey = await getKeyRow(db, municipality.label, 0, rounds[0], true);
  const nationalKey = await getKeyRow(db, municipality.label, 1, rounds[1], true);

  const session = await signSession(secret("SESSION_SECRET"), {
    id: idNumber,
    muni: municipality.label,
    rounds,
    iat: Date.now(),
    exp: Date.now() + 20 * 60 * 1000,
  });

  return {
    voterName: person.full_name,
    province: municipality.province,
    municipality: municipality.label,
    municipalityName: municipality.name,
    session,
    keys: {
      provincial: { n: provincialKey.n, e: provincialKey.e },
      national: { n: nationalKey.n, e: nationalKey.e },
    },
  };
}

// ----------------------------------------------------------------------------- route: issue tokens

async function issueTokens(body: Record<string, unknown>) {
  const session = await verifySession(secret("SESSION_SECRET"), body.session);
  const idNumber = String(session.id);
  const municipality = findMunicipality(session.muni);
  const rounds = session.rounds as number[];

  const blinded = body.blinded as Record<string, unknown> | undefined;
  const blindedValues = [parseBigHex(blinded?.provincial, "provincial"), parseBigHex(blinded?.national, "national")];

  // Voting hours: this person already passed the ID check, so they may finish while open or in the grace period.
  const db = getSupabase();
  const hours = await getVotingStatus(db);
  if (!mayFinish(hours)) throw new HttpError(409, closedMessage(hours), { votingClosed: true });

  // The area must not have moved to a new round (a re-vote) since the voter was identified.
  const { contract } = getChain();
  for (const ballot of [0, 1]) {
    if (Number(await contract.currentRound(ballot, municipality.id)) !== rounds[ballot]) {
      throw new HttpError(409, "Voting in your area changed while you were signing in. Please verify again.");
    }
  }

  // Claim BOTH ballots in one database statement. If this voter already has them, nothing is written.
  const claim = await db.from("token_issuance").insert([
    { id_number: idNumber, ballot_type: 0, round: rounds[0] },
    { id_number: idNumber, ballot_type: 1, round: rounds[1] },
  ]);
  if (claim.error) {
    if (claim.error.code === "23505") throw new HttpError(409, "Ballots have already been issued for this ID number.");
    throw new HttpError(500, `Could not record the ballot issuance: ${claim.error.message}`);
  }

  // Blind-sign. We never see the real tokens; we sign scrambled numbers.
  try {
    const signatures: string[] = [];
    for (const ballot of [0, 1]) {
      const row = await getKeyRow(db, municipality.label, ballot, rounds[ballot], false);
      const d = BigInt("0x" + await decryptHex(secret("KEY_ENCRYPTION_SECRET"), row.d_enc));
      signatures.push(blindSign(blindedValues[ballot], d, BigInt("0x" + row.n)).toString(16));
    }
    return { signatures: { provincial: signatures[0], national: signatures[1] } };
  } catch (err) {
    // Roll the claim back so a server fault does not lock the citizen out.
    for (const ballot of [0, 1]) {
      await db.from("token_issuance").delete()
        .eq("id_number", idNumber).eq("ballot_type", ballot).eq("round", rounds[ballot]);
    }
    throw err;
  }
}

// ----------------------------------------------------------------------------- route: cast

async function cast(body: Record<string, unknown>) {
  const list = body.ballots;
  if (!Array.isArray(list) || list.length !== 2) {
    throw new HttpError(400, "Both the provincial and the national ballot must be submitted together.");
  }

  const db = getSupabase();
  const hours = await getVotingStatus(db);
  if (!mayFinish(hours)) throw new HttpError(409, closedMessage(hours), { votingClosed: true });

  const { provider, contract } = getChain();
  if (!(await contract.electionOpen())) throw new HttpError(409, "The election is closed.");
  const partyCount = Number(await contract.partyCount());

  // Comments are checked BEFORE anything is recorded, so a rejected comment never costs the voter their ballot:
  // the app keeps the voter's tokens and lets them edit the comment and submit again.
  for (const item of list as Array<Record<string, unknown>>) {
    if (Number(item.choice) !== CHOICE_NO_VOTE) continue;
    const problem = commentProblem(item.comment);
    if (problem === "foul") throw new HttpError(400, "Foul language is not allowed in comments. Please change your comment and try again.");
    if (problem === "too_long") throw new HttpError(400, "Please keep your comment to 50 words or fewer and try again.");
  }

  const votes: Array<[string, number, number, number]> = [];
  const pendingComments: Array<Record<string, unknown>> = [];
  const summary: Array<{ ballot: string; choice: number; round: number }> = [];
  const seen = new Set<number>();
  let municipalityLabel = "";
  let provinceName = "";

  for (const item of list as Array<Record<string, unknown>>) {
    const ballot = ballotIndex(item.ballot);
    if (seen.has(ballot)) throw new HttpError(400, "Each ballot can only be submitted once.");
    seen.add(ballot);

    const token = String(item.token ?? "");
    if (!/^0x[0-9a-fA-F]{64}$/.test(token)) throw new HttpError(400, "A ballot token is malformed.");

    const municipality = findMunicipality(item.municipality);
    if (municipalityLabel && municipalityLabel !== municipality.label) {
      throw new HttpError(400, "Both ballots must be for the same municipality.");
    }
    municipalityLabel = municipality.label;
    provinceName = municipality.province;

    const choice = validateChoice(item.choice, partyCount);
    const round = Number(await contract.currentRound(ballot, municipality.id));

    // 1. Did OUR authority sign this token for THIS municipality, ballot and round?
    const key = await getKeyRow(db, municipality.label, ballot, round, false);
    const signature = parseBigHex(item.signature, "signature");
    const genuine = await verifyTokenSignature(ballot, token, signature, BigInt("0x" + key.e), BigInt("0x" + key.n));
    if (!genuine) {
      throw new HttpError(403, "A ballot token was not signed by the election authority for your area.");
    }

    // 2. Was the choice made by whoever holds the token?
    if (!(await verifyVoteSignature(token, ballot, choice, String(item.voteSignature ?? "")))) {
      throw new HttpError(403, "A vote signature does not match its ballot token.");
    }

    // 3. Not already used?
    if (await contract.tokenUsed(token)) throw new HttpError(409, "A ballot token has already been used to vote.");

    votes.push([token, ballot, municipality.id, choice]);
    summary.push({ ballot: BALLOT_NAMES[ballot], choice, round });

    if (choice === CHOICE_NO_VOTE) {
      const text = cleanComment(item.comment);
      if (text) {
        pendingComments.push({
          ballot_type: ballot,
          province: municipality.province,
          municipality: municipality.label,
          comment: text,
        });
      }
    }
  }

  // One protest comment for a protest on BOTH ballots is stored once and labelled "both ballots" (2).
  if (votes.length === 2 && votes.every((v) => v[3] === CHOICE_NO_VOTE) && pendingComments.length === 1) {
    pendingComments[0].ballot_type = 2;
  }

  // Both ballots go to the blockchain in ONE transaction: either both count or neither does.
  let receipt;
  try {
    const overrides = await feeOverrides(provider);
    const tx = await contract.castVotes(votes, overrides);
    receipt = await tx.wait(1);
  } catch (err) {
    const message = (err as { shortMessage?: string; message?: string }).shortMessage ?? (err as Error).message;
    console.error("Chain error:", message);
    throw new HttpError(502, `Blockchain rejected the request: ${message}`);
  }
  if (!receipt || receipt.status !== 1) throw new HttpError(502, "The blockchain transaction did not succeed.");

  // Special votes (cast on the special-votes day) are counted off-chain for the dashboard: province and time only,
  // nothing that identifies the voter or how they voted. A failure here never undoes the vote.
  if (hours.kind === "special") {
    const counted = await db.from("special_votes").insert({ province: provinceName, tx_hash: receipt.hash });
    if (counted.error) console.error("Could not count the special vote:", counted.error.message);
  }

  // Protest comments are stored off-chain and shown on the dashboard automatically, with the province only.
  // Comments that look like they identify someone (numbers, emails, links) are saved as "rejected" and never shown.
  // A failure here never undoes the vote.
  if (pendingComments.length > 0) {
    const saved = await db.from("protest_comments").insert(
      pendingComments.map((c) => ({
        ...c,
        tx_hash: receipt.hash,
        status: commentPrivacyRisk(String(c.comment)) ? "rejected" : "approved",
      })),
    );
    if (saved.error) console.error("Could not save protest comment:", saved.error.message);
  }

  return {
    txHash: receipt.hash,
    blockNumber: receipt.blockNumber,
    municipality: municipalityLabel,
    ballots: summary,
  };
}

// ----------------------------------------------------------------------------- router

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS_HEADERS });

  try {
    const path = new URL(req.url).pathname.replace(/\/+$/, "");

    // /health says exactly which server version is running, so you can always check what is deployed.
    if (req.method === "GET" && path.endsWith("/health")) {
      return reply({ ok: true, version: "3.7", features: ["fraud", "voting-hours", "windows", "special-voters-list", "admin-page"] });
    }
    // /ping touches the database on purpose, so the free Supabase project sees real activity and is not paused.
    if (req.method === "GET" && path.endsWith("/ping")) {
      const hours = await getVotingStatus(getSupabase());
      return reply({ ok: true, state: hours.state, serverTime: hours.serverTime });
    }
    // /status is public: the voter app and the dashboard use it for the countdown and the open/closed light.
    if (req.method === "GET" && path.endsWith("/status")) return reply(publicStatus(await getVotingStatus(getSupabase())));
    // /public-config: public facts about the contract, used by the admin page (an address on a public blockchain is not secret).
    if (req.method === "GET" && path.endsWith("/public-config")) {
      const db = getSupabase();
      const mode = await db.from("voting_config").select("mode").eq("id", 1).maybeSingle();
      const windows = await db.from("voting_windows").select("kind, open_at, close_at").order("open_at");
      return reply({
        contractAddress: secret("CONTRACT_ADDRESS"),
        chainId: Number(Deno.env.get("CHAIN_ID") ?? "11155111"),
        mode: mode.data?.mode ?? null,
        windows: windows.data ?? [],
      });
    }
    // /admin: every request must carry a message SIGNED by the election owner's wallet (see admin.ts).
    if (req.method === "POST" && path.endsWith("/admin")) return reply(await adminAction(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/fraud-address")) return reply(await fraudAddress(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/identify")) return reply(await identify(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/issue-tokens")) return reply(await issueTokens(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/cast")) return reply(await cast(await readJson(req)));
    throw new HttpError(404, "Unknown route.");
  } catch (err) {
    if (err instanceof HttpError) return reply({ error: err.message, ...(err.data ?? {}) }, err.status);
    console.error(err);
    return reply({ error: "Unexpected server error. Check the Edge Function logs." }, 500);
  }
});
