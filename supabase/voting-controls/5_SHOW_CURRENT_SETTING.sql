-- Just LOOKS at the current voting-hours setting. Changes nothing.
select mode,
       open_at  at time zone 'Africa/Johannesburg' as opens_sa_time,
       close_at at time zone 'Africa/Johannesburg' as closes_sa_time,
       cycle_start at time zone 'Africa/Johannesburg' as cycle_start_sa_time,
       open_minutes, closed_minutes, warn_minutes, grace_minutes,
       now() at time zone 'Africa/Johannesburg' as now_sa_time
from public.voting_config;

-- The voting windows (only used when mode = windows). Run this second part too, or select it alone.
select kind, open_at at time zone 'Africa/Johannesburg' as opens_sa_time, close_at at time zone 'Africa/Johannesburg' as closes_sa_time
from public.voting_windows order by open_at;
