-- v3.7 STEP: admin page + status board. Run ONCE in the Supabase SQL Editor (project sa-voting-test):
-- New query, paste ALL of this, Run. Safe to run twice. It only ADDS things.
-- Success looks like: a result row with admin_log_ready = true.

-- 1. A record of every change made from the admin page (who, what, when). Also stops a signed message from being used twice.
create table if not exists public.admin_log (
  id        bigint generated always as identity primary key,
  at        timestamptz not null default now(),
  address   text        not null,
  action    text        not null,
  details   jsonb,
  msg_hash  text        not null unique
);
alter table public.admin_log enable row level security;        -- no policies: only the server can use it

-- 2. Areas you mark as CONTESTED (a formal dispute). Shown on the dashboard's Status board.
--    ballot: 0 = provincial, 1 = national, 2 = both.   status: under_review | re_vote_ordered | resolved
create table if not exists public.contested_areas (
  id                bigint generated always as identity primary key,
  created_at        timestamptz not null default now(),
  municipality_code text        not null,
  ballot            smallint    not null default 2 check (ballot in (0, 1, 2)),
  status            text        not null default 'under_review' check (status in ('under_review', 're_vote_ordered', 'resolved')),
  note              text,
  visible           boolean     not null default true
);
alter table public.contested_areas enable row level security;  -- no policies: only you (SQL Editor) and the server can change it

-- 3. What the PUBLIC dashboard may read: area code, ballot, status and your note. Nothing about any voter.
create or replace view public.contested_public as
  select municipality_code, ballot, status, note, created_at
  from public.contested_areas
  where visible
  order by created_at desc;
grant select on public.contested_public to anon;

select exists (select 1 from information_schema.tables where table_name = 'admin_log') as admin_log_ready;
