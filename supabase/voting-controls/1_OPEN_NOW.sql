-- OPEN VOTING NOW and keep it open until you change it.
-- Supabase SQL Editor: New query, paste, Run. Voters can start within about 20 seconds.
update public.voting_config set mode = 'force_open', updated_at = now() where id = 1;
select mode, updated_at from public.voting_config;
