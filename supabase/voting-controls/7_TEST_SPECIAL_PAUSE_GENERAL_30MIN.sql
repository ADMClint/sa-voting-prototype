-- TEST of special votes, a pause and election day, using short windows. Starts RIGHT NOW:
--   minutes  0 to 30   SPECIAL VOTES open  (last 15 min: "about to close" warning)
--   minutes 30 to 60   PAUSED              (last 15 min: "will be opened ... have your ID ready" warning)
--   minutes 60 to 90   ELECTION DAY (general) open
--   after minute 90    voting is over: "VOTING CLOSED - FINAL RESULTS"
-- Supabase SQL Editor: New query, paste ALL of this, Run. Run v3_3_special_votes.sql first (once).
delete from public.voting_windows;
insert into public.voting_windows (kind, open_at, close_at) values
  ('special', now(),                        now() + interval '30 minutes'),
  ('general', now() + interval '60 minutes', now() + interval '90 minutes');
update public.voting_config set mode = 'windows', warn_minutes = 15, grace_minutes = 5, updated_at = now() where id = 1;
select kind, open_at at time zone 'Africa/Johannesburg' as opens_sa_time, close_at at time zone 'Africa/Johannesburg' as closes_sa_time from public.voting_windows order by open_at;
