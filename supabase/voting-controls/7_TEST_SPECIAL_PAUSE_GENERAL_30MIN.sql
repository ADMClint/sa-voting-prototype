-- TEST of special votes (with the approved list), a pause and election day. Starts RIGHT NOW:
--   minutes   0 to  45   SPECIAL VOTES open  (last 15 min: red "about to close" warning)
--   minutes  45 to  75   PAUSED              (last 15 min: amber "will be opened ... have your ID ready" warning)
--   minutes  75 to 120   ELECTION DAY (general) open
--   after minute 120     voting is over: "VOTING CLOSED - FINAL RESULTS"
-- Supabase SQL Editor: New query, paste ALL of this, Run.
-- Run these first (once): v3_3_special_votes.sql and v3_4_special_voters.sql.
delete from public.voting_windows;
insert into public.voting_windows (kind, open_at, close_at) values
  ('special', now(),                         now() + interval '45 minutes'),
  ('general', now() + interval '75 minutes', now() + interval '120 minutes');
update public.voting_config set mode = 'windows', warn_minutes = 15, grace_minutes = 5, updated_at = now() where id = 1;
select kind, open_at at time zone 'Africa/Johannesburg' as opens_sa_time, close_at at time zone 'Africa/Johannesburg' as closes_sa_time from public.voting_windows order by open_at;
