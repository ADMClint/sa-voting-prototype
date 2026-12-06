-- REAL SETTING: special votes 07:00 to 21:00 the day before, then PAUSED overnight, then election day 07:00 to 21:00.
-- *** BEFORE YOU RUN IT: change the two dates below (the lines marked <-- CHANGE). South African time is written as +02. ***
-- Supabase SQL Editor: New query, paste ALL of this, Run. Run v3_3_special_votes.sql first (once).
delete from public.voting_windows;
insert into public.voting_windows (kind, open_at, close_at) values
  ('special', timestamptz '2026-12-09 07:00:00+02', timestamptz '2026-12-09 21:00:00+02'),   -- <-- CHANGE the special votes day
  ('general', timestamptz '2026-12-10 07:00:00+02', timestamptz '2026-12-10 21:00:00+02');   -- <-- CHANGE the election day
update public.voting_config set mode = 'windows', warn_minutes = 15, grace_minutes = 5, updated_at = now() where id = 1;
select kind, open_at at time zone 'Africa/Johannesburg' as opens_sa_time, close_at at time zone 'Africa/Johannesburg' as closes_sa_time from public.voting_windows order by open_at;
