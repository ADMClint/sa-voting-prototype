// supabase/functions/voting-api/index.ts  (VERSION 2)
//
// NOTE: Supabase Edge Functions run on Deno (TypeScript), not Node.js.
//
// Three routes (the voter's two ballots, provincial then national, travel together):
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

// ----------------------------------------------------------------------------- HTTP helpers

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*", // Prototype only. In production, set your Vercel domain.
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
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

// ----------------------------------------------------------------------------- route: identify

async function identify(body: Record<string, unknown>) {
  const idNumber = String(body.idNumber ?? "").trim();
  const faceImage = String(body.faceImage ?? "");

  // 1. A structurally valid South African ID of an adult?
  const idCheck = validateSouthAfricanId(idNumber);
  if (!idCheck.valid) throw new HttpError(422, idCheck.reason ?? "Invalid ID number.");

  // 2. In the (mock) Home Affairs registry, with an area?
  const db = getSupabase();
  const lookup = await db.from("mock_registry")
    .select("id_number, full_name, province, municipality").eq("id_number", idNumber).maybeSingle();
  if (lookup.error) throw new HttpError(500, `Registry lookup failed: ${lookup.error.message}`);
  const person = lookup.data;
  if (!person) throw new HttpError(404, "This ID number was not found in the Home Affairs registry.");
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

  // The area must not have moved to a new round (a re-vote) since the voter was identified.
  const { contract } = getChain();
  for (const ballot of [0, 1]) {
    if (Number(await contract.currentRound(ballot, municipality.id)) !== rounds[ballot]) {
      throw new HttpError(409, "Voting in your area changed while you were signing in. Please verify again.");
    }
  }

  // Claim BOTH ballots in one database statement. If this voter already has them, nothing is written.
  const db = getSupabase();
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

  const { provider, contract } = getChain();
  if (!(await contract.electionOpen())) throw new HttpError(409, "The election is closed.");
  const partyCount = Number(await contract.partyCount());
  const db = getSupabase();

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

    if (req.method === "GET" && path.endsWith("/health")) return reply({ ok: true, version: 2 });
    if (req.method === "POST" && path.endsWith("/identify")) return reply(await identify(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/issue-tokens")) return reply(await issueTokens(await readJson(req)));
    if (req.method === "POST" && path.endsWith("/cast")) return reply(await cast(await readJson(req)));
    throw new HttpError(404, "Unknown route.");
  } catch (err) {
    if (err instanceof HttpError) return reply({ error: err.message }, err.status);
    console.error(err);
    return reply({ error: "Unexpected server error. Check the Edge Function logs." }, 500);
  }
});
