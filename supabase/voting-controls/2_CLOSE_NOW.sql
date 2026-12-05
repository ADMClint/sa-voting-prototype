-- CLOSE VOTING NOW. Nobody can start or finish a vote (no grace period for a manual close).
-- Supabase SQL Editor: New query, paste, Run.
update public.voting_config set mode = 'force_closed', updated_at = now() where id = 1;
select mode, updated_at from public.voting_config;
