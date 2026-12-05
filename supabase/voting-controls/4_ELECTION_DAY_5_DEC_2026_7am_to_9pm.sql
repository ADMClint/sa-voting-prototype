-- ELECTION DAY: opens 07:00 and closes 21:00 South African time on 5 December 2026, by itself.
-- Before 07:00 the app shows a countdown to opening (with the "have your ID ready" warning in the last 15 minutes).
-- At 21:00 voting stops; anyone already verified has 5 minutes (grace_minutes) to finish.
-- Supabase SQL Editor: New query, paste, Run.
update public.voting_config
   set mode = 'schedule',
       open_at  = timestamptz '2026-12-05 07:00:00+02',
       close_at = timestamptz '2026-12-05 21:00:00+02',
       warn_minutes = 15,
       grace_minutes = 5,
       updated_at = now()
 where id = 1;
select mode, open_at at time zone 'Africa/Johannesburg' as opens_sa_time, close_at at time zone 'Africa/Johannesburg' as closes_sa_time from public.voting_config;
