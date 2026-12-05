-- TEST MODE: starts RIGHT NOW. 30 minutes open (last 15 minutes: red "closing soon" warning),
-- then 30 minutes closed (last 15 minutes: "opens soon, have your ID ready" warning), then it repeats by itself.
-- Supabase SQL Editor: New query, paste, Run. To stop the test, run 1_OPEN_NOW or 2_CLOSE_NOW.
update public.voting_config
   set mode = 'test_cycle',
       cycle_start = now(),
       open_minutes = 30,
       closed_minutes = 30,
       warn_minutes = 15,
       grace_minutes = 5,
       updated_at = now()
 where id = 1;
select mode, cycle_start at time zone 'Africa/Johannesburg' as cycle_start_sa_time, open_minutes, closed_minutes, warn_minutes from public.voting_config;
