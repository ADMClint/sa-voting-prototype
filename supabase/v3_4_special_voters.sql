-- v3.5 STEP: the approved special-voters list. Run ONCE in the Supabase SQL Editor (project sa-voting-test):
-- New query, paste ALL of this, Run. Safe to run twice (the list is only filled if it is empty).
--
-- In real life a voter must APPLY for a special vote and be APPROVED. While special votes are open, only IDs on this
-- list can start a vote; everyone else is politely refused ("not approved for a special vote"). On election day it does not apply.
-- This fills the list with 30 of your TEST voters (ones that have not voted yet). To see which IDs are on it, run
-- voting-controls\9_SHOW_SPECIAL_TEST_IDS.sql.

create table if not exists public.special_voters (
  id_number  text        primary key references public.mock_registry (id_number),
  added_at   timestamptz not null default now()
);
alter table public.special_voters enable row level security;   -- no policies: only the server can use it

do $$
begin
  if (select count(*) from public.special_voters) = 0 then
    insert into public.special_voters (id_number)
    select r.id_number
    from public.mock_registry r
    where r.voter_status = 'active'
      and not exists (select 1 from public.token_issuance t where t.id_number = r.id_number)
    order by md5(r.id_number)
    limit 30;
  end if;
end $$;

-- Check: should show 30
select count(*) as approved_special_voters from public.special_voters;
