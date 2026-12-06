// supabase/functions/voting-api/votingwindow.ts
// Works out whether voting is OPEN or CLOSED right now, and when that changes next.
// Pure functions: no network, no database. The server reads one row (voting_config) and passes it in.
//
// MODES (set in the database table voting_config, see supabase/voting-controls):
//   force_open    open until you change it
//   force_closed  closed until you change it (an immediate stop: no grace period)
//   schedule      open from open_at to close_at (election day)
//   test_cycle    open_minutes open, then closed_minutes closed, repeating from cycle_start
//   windows       a list of voting windows in the table voting_windows, each marked "special" (special votes, the day
//                 before) or "general" (election day). Between windows voting is PAUSED; after the last one it is over.
// The clock is ALWAYS the server's clock, never the voter's phone, so nobody can vote late by changing their phone's time.

export interface VotingConfig {
  mode: string;
  open_at: string | null;
  close_at: string | null;
  cycle_start: string | null;
  open_minutes: number;
  closed_minutes: number;
  warn_minutes: number;
  grace_minutes: number;
}

export interface VotingWindow {
  kind: string;                                // "special" or "general"
  open_at: string;
  close_at: string;
}

export interface VotingStatus {
  state: "open" | "closed";
  mode: string;
  serverTime: number;                          // milliseconds since 1970 on the server clock
  nextChangeAt: number | null;                 // when it flips to the other state (null = no planned change)
  nextChange: "closes" | "opens" | null;
  warning: "closing_soon" | "opening_soon" | null;
  warnSeconds: number;
  final: boolean;                              // true once a schedule has ended: results are final
  started: boolean;                            // true once voting has opened at least once (so a closed gap means "paused")
  kind: string | null;                         // kind of the window that is open now, or that has just closed ("special" / "general")
  nextKind: string | null;                     // kind of the window that opens next
  closedSinceMs: number | null;                // how long ago an automatic close happened (for the grace period)
  graceMs: number;
}

const MINUTE = 60_000;

export function computeVotingStatus(cfg: VotingConfig, now: number, windows: VotingWindow[] = []): VotingStatus {
  const warnMs = Math.max(0, Number(cfg.warn_minutes) || 0) * MINUTE;
  const base: VotingStatus = {
    state: "closed", mode: cfg.mode, serverTime: now, nextChangeAt: null, nextChange: null,
    warning: null, warnSeconds: Math.round(warnMs / 1000), final: false, closedSinceMs: null,
    started: false, kind: null, nextKind: null,
    graceMs: Math.max(0, Number(cfg.grace_minutes) || 0) * MINUTE,
  };

  const finish = (
    state: "open" | "closed", next: number | null, closedSince: number | null, final = false,
    extra: { started?: boolean; kind?: string | null; nextKind?: string | null } = {},
  ): VotingStatus => {
    const out: VotingStatus = {
      ...base, state, nextChangeAt: next, closedSinceMs: closedSince, final,
      started: extra.started ?? (state === "open"), kind: extra.kind ?? null, nextKind: extra.nextKind ?? null,
    };
    if (next !== null) {
      out.nextChange = state === "open" ? "closes" : "opens";
      if (warnMs > 0 && next - now <= warnMs) out.warning = state === "open" ? "closing_soon" : "opening_soon";
    }
    return out;
  };

  switch (cfg.mode) {
    case "force_open":
      return finish("open", null, null);
    case "force_closed":
      return finish("closed", null, null);
    case "schedule": {
      const open = cfg.open_at ? Date.parse(cfg.open_at) : NaN;
      const close = cfg.close_at ? Date.parse(cfg.close_at) : NaN;
      if (Number.isNaN(open) || Number.isNaN(close) || close <= open) return finish("closed", null, null); // safe default
      if (now < open) return finish("closed", open, null, false, { started: false });
      if (now < close) return finish("open", close, null);
      return finish("closed", null, now - close, true, { started: true });
    }
    case "test_cycle": {
      const start = cfg.cycle_start ? Date.parse(cfg.cycle_start) : NaN;
      const openMs = Math.max(1, Number(cfg.open_minutes) || 30) * MINUTE;
      const closedMs = Math.max(1, Number(cfg.closed_minutes) || 30) * MINUTE;
      if (Number.isNaN(start)) return finish("closed", null, null);
      if (now < start) return finish("closed", start, null, false, { started: false });
      const position = (now - start) % (openMs + closedMs);
      if (position < openMs) return finish("open", now + (openMs - position), null);
      return finish("closed", now + (openMs + closedMs - position), position - openMs, false, { started: true });
    }
    case "windows": {
      const list = windows
        .map((w) => ({ kind: w.kind, open: Date.parse(w.open_at), close: Date.parse(w.close_at) }))
        .filter((w) => !Number.isNaN(w.open) && !Number.isNaN(w.close) && w.close > w.open)
        .sort((a, b) => a.open - b.open);
      if (list.length === 0) return finish("closed", null, null); // no windows set: safe default
      const current = list.find((w) => w.open <= now && now < w.close);
      if (current) return finish("open", current.close, null, false, { kind: current.kind });
      const previous = [...list].reverse().find((w) => w.close <= now);
      const upcoming = list.find((w) => w.open > now);
      return finish(
        "closed",
        upcoming ? upcoming.open : null,
        previous ? now - previous.close : null,
        !upcoming,
        { started: Boolean(previous), kind: previous ? previous.kind : null, nextKind: upcoming ? upcoming.kind : null },
      );
    }
    default:
      return finish("closed", null, null);
  }
}

/**
 * May this person START a vote right now? Only while voting is open.
 */
export function mayStart(status: VotingStatus): boolean {
  return status.state === "open";
}

/**
 * May someone who ALREADY started (passed the ID check) FINISH? While open, or for a short grace period
 * after an automatic closing time. A manual close (force_closed) has no grace period.
 */
export function mayFinish(status: VotingStatus): boolean {
  if (status.state === "open") return true;
  return status.closedSinceMs !== null && status.closedSinceMs <= status.graceMs;
}

/** The part of the status that is safe to show to the public. */
export function publicStatus(status: VotingStatus) {
  return {
    state: status.state,
    mode: status.mode,
    serverTime: status.serverTime,
    nextChangeAt: status.nextChangeAt,
    nextChange: status.nextChange,
    warning: status.warning,
    warnSeconds: status.warnSeconds,
    final: status.final,
    started: status.started,
    kind: status.kind,
    nextKind: status.nextKind,
  };
}
