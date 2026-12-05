-- v3 STEP 1 of 2. Run ONCE in the Supabase SQL Editor (project sa-voting-test): New query, paste ALL of this, Run.
-- Safe to run twice. It only ADDS things; your votes, voters, keys and comments are not touched.
-- Success looks like: "Success. No rows returned" and, at the bottom, one row showing mode = force_open.

-- 1. The voters' roll gets a status: active (normal), deceased, or foreign_national.
alter table public.mock_registry add column if not exists voter_status text not null default 'active';
do $$ begin
  alter table public.mock_registry add constraint mock_registry_voter_status_check
    check (voter_status in ('active', 'deceased', 'foreign_national'));
exception when duplicate_object then null; end $$;

-- 2. Protest comments: 2 now means "this protest applied to BOTH ballots" (one comment, stored once).
alter table public.protest_comments drop constraint if exists protest_comments_ballot_type_check;
alter table public.protest_comments add constraint protest_comments_ballot_type_check check (ballot_type in (0, 1, 2));

-- 3. Voting hours. ONE row. mode says how voting is controlled:
--      force_open    voting is open until you change it (this is the safe starting mode)
--      force_closed  voting is closed until you change it (immediate stop, no grace period)
--      schedule      opens at open_at and closes at close_at (election day)
--      test_cycle    repeats: open_minutes open, then closed_minutes closed, starting at cycle_start
create table if not exists public.voting_config (
  id             smallint    primary key default 1 check (id = 1),
  mode           text        not null default 'force_open'
                 check (mode in ('force_open', 'force_closed', 'schedule', 'test_cycle')),
  open_at        timestamptz,
  close_at       timestamptz,
  cycle_start    timestamptz,
  open_minutes   integer     not null default 30 check (open_minutes > 0),
  closed_minutes integer     not null default 30 check (closed_minutes > 0),
  warn_minutes   integer     not null default 15 check (warn_minutes >= 0),
  grace_minutes  integer     not null default 5  check (grace_minutes >= 0),
  updated_at     timestamptz not null default now()
);
alter table public.voting_config enable row level security;   -- no policies: only the server can use it
insert into public.voting_config (id) values (1) on conflict (id) do nothing;

-- 4. Attempted-fraud records (deceased or foreign-national ID presented at a voting station).
--    PRIVATE: only the server writes here, and only you (in the Supabase dashboard) can read it.
create table if not exists public.fraud_attempts (
  id            bigint generated always as identity primary key,
  created_at    timestamptz not null default now(),
  id_number     text        not null,
  full_name     text,
  category      text        not null check (category in ('deceased', 'foreign_national')),
  province      text        not null,
  municipality  text        not null,
  station       text        not null,
  photo_path    text,                       -- the picture, in the private storage bucket fraud-evidence
  address       text,                       -- filled in when the person enters an address on the screen
  address_at    timestamptz,
  review_status text        not null default 'new'
                check (review_status in ('new', 'under_review', 'referred_to_iec', 'closed')),
  notes         text
);
alter table public.fraud_attempts enable row level security;  -- no policies: only the server can use it

-- 5. What the PUBLIC dashboard may read: counts per province and category. Never names, IDs, photos or addresses.
create or replace view public.fraud_counts_public as
  select province, category, count(*)::int as attempts
  from public.fraud_attempts
  group by province, category;
grant select on public.fraud_counts_public to anon;

-- 6. A PRIVATE place for the evidence photos (not public: nobody can open a photo by guessing a link).
insert into storage.buckets (id, name, public) values ('fraud-evidence', 'fraud-evidence', false)
on conflict (id) do nothing;

-- Check: you should see one row with mode = force_open
select id, mode, open_minutes, closed_minutes, warn_minutes, grace_minutes from public.voting_config;
