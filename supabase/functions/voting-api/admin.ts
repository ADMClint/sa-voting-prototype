// supabase/functions/voting-api/admin.ts
// Pure helpers for the ADMIN PAGE (no network, no database), so they can be tested on their own.
//
// How the admin page proves who it is: the page asks the election owner's wallet (MetaMask) to SIGN a short text message.
// The server checks that the signature really comes from the owner address recorded in the voting contract. Nothing secret
// is ever typed into the page and nobody else can produce that signature. Every signed message is single-use and expires fast.

export const ADMIN_HEADER = "SA Voting prototype - admin action";
export const MESSAGE_MAX_AGE_MS = 120_000;
export const ALLOWED_MODES = ["force_open", "force_closed", "windows"];

export interface AdminRequest {
  action: string;
  payload: Record<string, unknown>;
  timestamp: number;
}

/** Reads the signed text. Format (4 lines):
 *    SA Voting prototype - admin action
 *    action: set_mode
 *    payload: {"mode":"force_open"}
 *    timestamp: 1796000000000
 */
export function parseAdminMessage(message: string, now: number, maxAgeMs = MESSAGE_MAX_AGE_MS): AdminRequest {
  const lines = message.split("\n").map((l) => l.trim());
  if (lines.length !== 4 || lines[0] !== ADMIN_HEADER) throw new Error("This is not a valid admin message.");
  const read = (prefix: string): string => {
    const line = lines.find((l) => l.startsWith(prefix));
    if (!line) throw new Error("This is not a valid admin message.");
    return line.slice(prefix.length).trim();
  };
  const action = read("action:");
  if (!/^[a-z_]{3,30}$/.test(action)) throw new Error("Unknown admin action.");
  let payload: Record<string, unknown>;
  try {
    const parsed = JSON.parse(read("payload:"));
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("bad");
    payload = parsed as Record<string, unknown>;
  } catch {
    throw new Error("The admin message has an unreadable payload.");
  }
  const timestamp = Number(read("timestamp:"));
  if (!Number.isFinite(timestamp)) throw new Error("The admin message has no valid time.");
  if (Math.abs(now - timestamp) > maxAgeMs) {
    throw new Error("This admin message has expired. Please press the button again (and check your computer's clock).");
  }
  return { action, payload, timestamp };
}

export interface VotingWindowInput {
  kind: string;
  open_at: string;
  close_at: string;
}

/** Checks a list of voting windows typed on the admin page. Returns them cleaned up and in time order. */
export function validateWindows(raw: unknown): VotingWindowInput[] {
  if (!Array.isArray(raw)) throw new Error("The windows must be a list.");
  if (raw.length > 10) throw new Error("Please use at most 10 voting windows.");
  const out: VotingWindowInput[] = [];
  for (const item of raw as Array<Record<string, unknown>>) {
    const kind = String(item?.kind ?? "");
    if (kind !== "special" && kind !== "general") throw new Error("Each window must be 'special' or 'general'.");
    const open = Date.parse(String(item?.open_at ?? ""));
    const close = Date.parse(String(item?.close_at ?? ""));
    if (Number.isNaN(open) || Number.isNaN(close)) throw new Error("A voting window has an unreadable date or time.");
    if (close <= open) throw new Error("A voting window must close after it opens.");
    if (close - open > 3 * 24 * 3600 * 1000) throw new Error("A single voting window cannot be longer than 3 days.");
    out.push({ kind, open_at: new Date(open).toISOString(), close_at: new Date(close).toISOString() });
  }
  out.sort((a, b) => Date.parse(a.open_at) - Date.parse(b.open_at));
  for (let i = 1; i < out.length; i++) {
    if (Date.parse(out[i].open_at) < Date.parse(out[i - 1].close_at)) throw new Error("Voting windows must not overlap.");
  }
  return out;
}

export type PresetPlan =
  | { kind: "cycle"; cycle_start: string; open_minutes: number; closed_minutes: number }
  | { kind: "windows"; windows: VotingWindowInput[] };

/** The two test presets (they replace the old SQL files 3 and 7). */
export function presetPlan(name: string, now: number): PresetPlan {
  const at = (minutes: number) => new Date(now + minutes * 60_000).toISOString();
  if (name === "cycle30") return { kind: "cycle", cycle_start: at(0), open_minutes: 30, closed_minutes: 30 };
  if (name === "special_pause_general") {
    return {
      kind: "windows",
      windows: [
        { kind: "special", open_at: at(0), close_at: at(45) },
        { kind: "general", open_at: at(75), close_at: at(120) },
      ],
    };
  }
  throw new Error("Unknown test preset.");
}
