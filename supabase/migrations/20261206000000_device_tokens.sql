-- Device tokens: a narrow credential for the watcher on a user's own computer.
--
-- The watcher asks "is anything waiting for me?" every couple of minutes without
-- starting Claude. It holds a device token, not a sign-in, and that token can do
-- exactly one thing: read the caller's pending count through device_pending().
-- Only a SHA-256 hash of each token is stored.
--
-- Who may do what
--   The signed-in user, through row-level security, own rows only: create a token
--   (the server makes the secret and sends only its hash), list tokens without
--   their hashes, revoke one. A revoked token stays revoked.
--   device_pending(): the server only, with the service role.

create table public.device_tokens (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name         text not null check (char_length(name) between 1 and 64 and name !~ '[\n\r\t]'),
  token_hash   text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
  created_at   timestamptz not null default now(),
  last_used_at timestamptz,
  revoked_at   timestamptz
);
create index device_tokens_user_idx on public.device_tokens (user_id, created_at);

alter table public.device_tokens enable row level security;

revoke all on public.device_tokens from anon, authenticated;
-- Column grants: a user never reads token_hash back, and can change only revoked_at.
grant select (id, user_id, name, created_at, last_used_at, revoked_at) on public.device_tokens to authenticated;
grant insert (name, token_hash)                                      on public.device_tokens to authenticated;
grant update (revoked_at)                                            on public.device_tokens to authenticated;
grant all on public.device_tokens to service_role;

create policy "device tokens: read own"   on public.device_tokens for select to authenticated using ((select auth.uid()) = user_id);
create policy "device tokens: insert own" on public.device_tokens for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "device tokens: update own" on public.device_tokens for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- At most 10 live tokens per user. Runs as the caller, so it counts their own rows.
create function public.device_tokens_cap() returns trigger
language plpgsql set search_path = '' as $$
begin
  -- Two creations at once must not both see 9: take turns per user.
  perform pg_advisory_xact_lock(hashtextextended('device_tokens:' || new.user_id::text, 0));
  if (select count(*) from public.device_tokens t
       where t.user_id = new.user_id and t.revoked_at is null) >= 10 then
    raise exception 'too many device tokens' using errcode = 'P0001', hint = 'Revoke one first.';
  end if;
  return new;
end $$;

-- A revoked token stays revoked, and revocation time is the server's clock.
create function public.device_tokens_keep_revoked() returns trigger
language plpgsql set search_path = '' as $$
begin
  if old.revoked_at is not null then
    new.revoked_at := old.revoked_at;
  elsif new.revoked_at is not null then
    new.revoked_at := now();
  end if;
  return new;
end $$;

create trigger device_tokens_cap          before insert on public.device_tokens for each row execute function public.device_tokens_cap();
create trigger device_tokens_keep_revoked before update on public.device_tokens for each row execute function public.device_tokens_keep_revoked();

-- The watcher's question. Pending means exactly what claim_next_entry() would
-- take: queued, or processing with an expired lease. Returns no row for an
-- unknown or revoked token, and writes nothing for one. Called only by the server, with the service role,
-- which bypasses row-level security; so the user is pinned by the token here.
create function public.device_pending(p_token_hash text)
returns table (pending integer) language plpgsql set search_path = '' as $$
declare
  v_user uuid;
begin
  select t.user_id into v_user
    from public.device_tokens t
   where t.token_hash = p_token_hash and t.revoked_at is null;
  if v_user is null then
    return;
  end if;
  -- At most one write a minute per token, however often the watcher asks.
  update public.device_tokens t
     set last_used_at = now()
   where t.token_hash = p_token_hash
     and (t.last_used_at is null or t.last_used_at < now() - interval '1 minute');
  return query
    select count(*)::integer
      from public.library_entries e
     where e.user_id = v_user
       and (e.state = 'queued' or (e.state = 'processing' and e.lease_expires_at < now()));
end $$;

-- Supabase grants execute on new public functions to every API role by default.
revoke execute on function public.device_tokens_cap()           from public, anon, authenticated;
revoke execute on function public.device_tokens_keep_revoked()  from public, anon, authenticated;
revoke execute on function public.device_pending(text)          from public, anon, authenticated;
grant  execute on function public.device_pending(text)          to service_role;
