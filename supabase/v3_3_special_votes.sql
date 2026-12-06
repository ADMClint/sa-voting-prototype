-- v3.4 STEP: special votes + voting windows. Run ONCE in the Supabase SQL Editor (project sa-voting-test):
-- New query, paste ALL of this, Run. Safe to run twice. It only ADDS things; votes, voters, keys and comments are untouched.
-- Success looks like: a result row showing mode_options with 'windows' in it (the last line of this file).

-- 1. Voting windows: a list of opening periods, each "special" (special votes, the day before) or "general" (election day).
--    Between windows voting is PAUSED. It is used when voting_config.mode = 'windows' (see voting-controls\7_ and 8_).
create table if not exists public.voting_windows (
  id       bigint generated always as identity primary key,
  kind     text        not null check (kind in ('special', 'general')),
  open_at  timestamptz not null,
  close_at timestamptz not null,
  check (close_at > open_at)
);
alter table public.voting_windows enable row level security;   -- no policies: only the server can use it

-- 2. voting_config may now use the 'windows' mode.
alter table public.voting_config drop constraint if exists voting_config_mode_check;
alter table public.voting_config add constraint voting_config_mode_check
  check (mode in ('force_open', 'force_closed', 'schedule', 'test_cycle', 'windows'));

-- 3. One row per special vote that was cast (province and time only: nothing that identifies the voter or how they voted).
create table if not exists public.special_votes (
  id         bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  province   text        not null,
  tx_hash    text
);
alter table public.special_votes enable row level security;    -- no policies: only the server can use it

-- 4. What the PUBLIC dashboard may read: counts per province only.
create or replace view public.special_counts_public as
  select province, count(*)::int as votes
  from public.special_votes
  group by province;
grant select on public.special_counts_public to anon;

-- Check: shows the list of allowed modes, which must include 'windows'
select pg_get_constraintdef(oid) as mode_options from pg_constraint where conname = 'voting_config_mode_check';
