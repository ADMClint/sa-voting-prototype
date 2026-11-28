-- Version 2 database tables. Run once in the Supabase SQL Editor (New query, paste, Run).
-- Safe to run twice. It does not touch your existing mock_registry data.

-- 1. Which voter was issued which ballot tokens, per round (so nobody can get two sets).
create table if not exists public.token_issuance (
  id_number   text        not null references public.mock_registry (id_number),
  ballot_type smallint    not null check (ballot_type in (0, 1)),   -- 0 provincial, 1 national
  round       integer     not null check (round >= 1),
  issued_at   timestamptz not null default now(),
  primary key (id_number, ballot_type, round)
);
alter table public.token_issuance enable row level security;      -- no policies: only the server can use it

-- 2. Signing keys, one per municipality, ballot and round. The private half is stored ENCRYPTED.
create table if not exists public.signing_keys (
  municipality text        not null,
  ballot_type  smallint    not null check (ballot_type in (0, 1)),
  key_version  integer     not null check (key_version >= 1),
  n            text        not null,
  e            text        not null,
  d_enc        text        not null,
  created_at   timestamptz not null default now(),
  primary key (municipality, ballot_type, key_version)
);
alter table public.signing_keys enable row level security;         -- no policies: only the server can use it

-- 3. Protest comments. They wait for moderation before anyone can see them.
create table if not exists public.protest_comments (
  id           bigint generated always as identity primary key,
  ballot_type  smallint    not null check (ballot_type in (0, 1)),
  province     text        not null,
  municipality text        not null,
  tx_hash      text,
  comment      text        not null check (char_length(comment) between 1 and 280),
  status       text        not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  created_at   timestamptz not null default now()
);
alter table public.protest_comments enable row level security;     -- no policies: only the server can use it

-- 4. What the public dashboard may read: approved comments only, and only the PROVINCE
--    (a small municipality plus a comment could point to one person).
create or replace view public.approved_comments as
  select id, ballot_type, province, comment, created_at
  from public.protest_comments
  where status = 'approved';
grant select on public.approved_comments to anon;
