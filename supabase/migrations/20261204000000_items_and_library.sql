-- Summarizer data store.
--
-- items            shared: one row per piece of media, keyed by platform + id
-- item_aliases     shared: other platform + id pairs that mean the same item
-- library_entries  per user: the queue and the library (one row per user per item)
-- user_settings    per user: one row
--
-- Who may write what
--   Per-user tables: the signed-in user, through row-level security, own rows only.
--   Shared tables: nobody who signs in. Only the server writes them, with the
--   service role, after it has resolved the link itself. A signed-in user holds a
--   token that works against this database directly, so anything a user could
--   write to a shared row, any user could forge for everyone else. A user reads a
--   shared item only once it is in their own library.

-- ---------------------------------------------------------------- shared

create table public.items (
  id               uuid primary key default gen_random_uuid(),
  platform         text not null check (platform ~ '^[a-z][a-z0-9_]{1,31}$'),
  platform_id      text not null check (char_length(platform_id) between 1 and 512),
  canonical_url    text not null check (canonical_url ~ '^https://' and char_length(canonical_url) <= 2048),
  media_type       text not null check (media_type in ('video', 'audio')),
  title            text check (char_length(title) <= 500),
  creator          text check (char_length(creator) <= 300),
  duration_seconds integer check (duration_seconds between 0 and 864000),
  language         text check (language ~ '^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$'),
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  unique (platform, platform_id)
);

create table public.item_aliases (
  platform    text not null check (platform ~ '^[a-z][a-z0-9_]{1,31}$'),
  platform_id text not null check (char_length(platform_id) between 1 and 512),
  item_id     uuid not null references public.items (id) on delete cascade,
  created_at  timestamptz not null default now(),
  primary key (platform, platform_id)
);
create index item_aliases_item_id_idx on public.item_aliases (item_id);

-- ---------------------------------------------------------------- per user

create table public.library_entries (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null default auth.uid() references auth.users (id) on delete cascade,
  item_id          uuid not null references public.items (id) on delete restrict,
  state            text not null default 'queued' check (state in ('queued', 'processing', 'done', 'failed')),
  -- Where the item was added: 'page', or 'skill:<name>'.
  origin           text not null check (origin ~ '^[a-z][a-z0-9_:-]{0,39}$'),
  summary          jsonb check (summary is null or (jsonb_typeof(summary) = 'object' and pg_column_size(summary) <= 262144)),
  error            text check (char_length(error) <= 300 and error !~ '[\n\r]'),
  attempts         integer not null default 0 check (attempts >= 0),
  requested_at     timestamptz not null default now(),
  claimed_at       timestamptz,
  lease_expires_at timestamptz,
  summarized_at    timestamptz,
  failed_at        timestamptz,
  updated_at       timestamptz not null default now(),
  unique (user_id, item_id),
  constraint done_has_summary      check (state <> 'done' or (summary is not null and summarized_at is not null)),
  constraint processing_has_lease  check (state <> 'processing' or lease_expires_at is not null),
  constraint failed_has_error      check (state <> 'failed' or error is not null)
);
create index library_entries_queue_idx   on public.library_entries (user_id, state, requested_at);
create index library_entries_library_idx on public.library_entries (user_id, summarized_at desc) where summary is not null;
create index library_entries_item_idx    on public.library_entries (item_id);

create table public.user_settings (
  user_id     uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  page_url    text check (page_url ~ '^https://' and char_length(page_url) <= 2048),
  preferences jsonb not null default '{}'::jsonb
              check (jsonb_typeof(preferences) = 'object' and pg_column_size(preferences) <= 16384),
  updated_at  timestamptz not null default now()
);

create function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

create trigger items_touch           before update on public.items           for each row execute function public.touch_updated_at();
create trigger library_entries_touch before update on public.library_entries for each row execute function public.touch_updated_at();
create trigger user_settings_touch   before update on public.user_settings   for each row execute function public.touch_updated_at();

-- ---------------------------------------------------------------- row-level security

alter table public.items           enable row level security;
alter table public.item_aliases    enable row level security;
alter table public.library_entries enable row level security;
alter table public.user_settings   enable row level security;

revoke all on public.items, public.item_aliases, public.library_entries, public.user_settings from anon, authenticated;
grant select                         on public.items           to authenticated;
grant select, insert, update, delete on public.library_entries to authenticated;
grant select, insert, update, delete on public.user_settings   to authenticated;
grant all on public.items, public.item_aliases, public.library_entries, public.user_settings to service_role;

create policy "entries: read own"   on public.library_entries for select to authenticated using ((select auth.uid()) = user_id);
create policy "entries: insert own" on public.library_entries for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "entries: update own" on public.library_entries for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "entries: delete own" on public.library_entries for delete to authenticated using ((select auth.uid()) = user_id);

create policy "settings: read own"   on public.user_settings for select to authenticated using ((select auth.uid()) = user_id);
create policy "settings: insert own" on public.user_settings for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "settings: update own" on public.user_settings for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "settings: delete own" on public.user_settings for delete to authenticated using ((select auth.uid()) = user_id);

-- Read-only for users, and only the items in their own library. No write policy
-- and no write grant: see the note at the top.
create policy "items: read if in own library" on public.items for select to authenticated
  using (exists (
    select 1 from public.library_entries e
    where e.item_id = items.id and e.user_id = (select auth.uid())
  ));
-- item_aliases: no policy and no grant for signed-in users at all.

-- ---------------------------------------------------------------- functions the user calls
-- All run as the caller (security invoker), so row-level security still decides.

-- Add an item to the caller's queue. Also the retry path: a failed entry, or one
-- whose claim expired, goes back to queued. A done entry is left alone unless
-- p_resummarize is set.
create function public.enqueue_entry(p_item_id uuid, p_origin text, p_resummarize boolean default false)
returns jsonb language plpgsql set search_path = '' as $$
declare
  v_uid uuid := (select auth.uid());
  v_row public.library_entries;
  v_outcome text;
begin
  insert into public.library_entries (item_id, origin)
  values (p_item_id, p_origin)
  on conflict (user_id, item_id) do nothing
  returning * into v_row;

  if found then
    v_outcome := 'queued';
  else
    update public.library_entries e
       set state = 'queued', error = null, failed_at = null, claimed_at = null,
           lease_expires_at = null, requested_at = now()
     where e.user_id = v_uid and e.item_id = p_item_id
       and (e.state = 'failed'
            or (e.state = 'done' and p_resummarize)
            or (e.state = 'processing' and e.lease_expires_at < now()))
    returning * into v_row;
    if found then
      v_outcome := 'requeued';
    else
      select * into v_row from public.library_entries e where e.user_id = v_uid and e.item_id = p_item_id;
      v_outcome := 'already_' || v_row.state;
    end if;
  end if;
  return jsonb_build_object('outcome', v_outcome, 'entry', to_jsonb(v_row));
end $$;

-- Take the caller's oldest waiting entry. One statement: the inner select locks
-- the row and skips rows another run has locked, so two runs never get the same
-- entry. A processing entry whose lease has run out counts as waiting, which is
-- how a crashed run frees its job.
create function public.claim_next_entry(p_lease_seconds integer default 900)
returns setof public.library_entries language sql set search_path = '' as $$
  update public.library_entries e
     set state = 'processing',
         claimed_at = now(),
         lease_expires_at = now() + make_interval(secs => greatest(30, least(coalesce(p_lease_seconds, 900), 3600))),
         attempts = e.attempts + 1,
         error = null,
         failed_at = null
   where e.id = (
     select c.id from public.library_entries c
      where c.user_id = (select auth.uid())
        and (c.state = 'queued' or (c.state = 'processing' and c.lease_expires_at < now()))
      order by c.requested_at, c.id
      for update skip locked
      limit 1)
  returning e.*;
$$;

-- Store a summary. Creates the entry when the item was never queued (a skill
-- summarizing a link directly); origin is kept from when the entry was first added.
create function public.save_entry_summary(p_item_id uuid, p_summary jsonb, p_origin text)
returns setof public.library_entries language sql set search_path = '' as $$
  insert into public.library_entries (item_id, origin, state, summary, summarized_at)
  values (p_item_id, p_origin, 'done', p_summary, now())
  on conflict (user_id, item_id) do update
     set state = 'done', summary = excluded.summary, summarized_at = now(),
         error = null, failed_at = null, lease_expires_at = null
  returning *;
$$;

-- Mark a waiting or running entry failed. A done entry is never changed here.
create function public.fail_entry(p_item_id uuid, p_error text)
returns setof public.library_entries language sql set search_path = '' as $$
  update public.library_entries e
     set state = 'failed', error = p_error, failed_at = now(), lease_expires_at = null
   where e.user_id = (select auth.uid()) and e.item_id = p_item_id
     and e.state in ('queued', 'processing')
  returning e.*;
$$;

-- The caller's library: entries that have a summary, newest first, optional
-- case-insensitive text search over title, creator, bottom line and key ideas. total_count is the count before paging.
create function public.search_library(p_query text default null, p_rating text default null, p_limit integer default 20, p_offset integer default 0)
returns table (
  item_id uuid, platform text, platform_id text, canonical_url text, media_type text,
  title text, creator text, duration_seconds integer, language text,
  state text, origin text, rating text, bottom_line text,
  summarized_at timestamptz, total_count bigint
) language sql stable set search_path = '' as $$
  select i.id, i.platform, i.platform_id, i.canonical_url, i.media_type,
         coalesce(i.title, e.summary ->> 'title'),
         coalesce(i.creator, e.summary ->> 'creator'),
         coalesce(i.duration_seconds, case when jsonb_typeof(e.summary -> 'durationSeconds') = 'number'
                                           then (e.summary ->> 'durationSeconds')::numeric::integer end),
         coalesce(i.language, e.summary ->> 'language'),
         e.state, e.origin, e.summary ->> 'rating', e.summary ->> 'bottomLine',
         e.summarized_at, count(*) over ()
    from public.library_entries e
    join public.items i on i.id = e.item_id
   where e.user_id = (select auth.uid())
     and e.summary is not null
     and (p_rating is null or e.summary ->> 'rating' = p_rating)
     and (coalesce(p_query, '') = ''
          or concat_ws(' ', i.title, i.creator, e.summary ->> 'title', e.summary ->> 'creator',
                       e.summary ->> 'bottomLine',
                       jsonb_path_query_array(e.summary, '$.keyIdeas[*].idea')::text)
             ilike '%' || replace(replace(replace(p_query, '\', '\\'), '%', '\%'), '_', '\_') || '%')
   order by e.summarized_at desc, e.id
   limit greatest(1, least(coalesce(p_limit, 20), 50))
  offset greatest(0, coalesce(p_offset, 0));
$$;

-- ---------------------------------------------------------------- functions only the server calls

create function public.find_item(p_platform text, p_platform_id text)
returns setof public.items language sql stable set search_path = '' as $$
  select i.* from public.items i
   where i.platform = p_platform and i.platform_id = p_platform_id
  union
  select i.* from public.item_aliases a join public.items i on i.id = a.item_id
   where a.platform = p_platform and a.platform_id = p_platform_id
  limit 1;
$$;

-- Create or refresh a shared item from metadata the server resolved itself.
-- p_aliases is a JSON array of {"platform": ..., "platform_id": ...}. If the key
-- or any alias already points at an item, that item is reused, so two links to
-- the same episode land on one record. New metadata fills in; it never blanks.
create function public.upsert_item(
  p_platform text, p_platform_id text, p_canonical_url text, p_media_type text,
  p_title text default null, p_creator text default null,
  p_duration_seconds integer default null, p_language text default null,
  p_aliases jsonb default '[]'::jsonb)
returns setof public.items language plpgsql set search_path = '' as $$
declare
  v_id uuid;
  v_alias jsonb;
begin
  select f.id into v_id from public.find_item(p_platform, p_platform_id) f;
  if v_id is null then
    for v_alias in select * from jsonb_array_elements(coalesce(p_aliases, '[]'::jsonb)) loop
      select f.id into v_id from public.find_item(v_alias ->> 'platform', v_alias ->> 'platform_id') f;
      exit when v_id is not null;
    end loop;
  end if;

  if v_id is null then
    insert into public.items (platform, platform_id, canonical_url, media_type, title, creator, duration_seconds, language)
    values (p_platform, p_platform_id, p_canonical_url, p_media_type, p_title, p_creator, p_duration_seconds, p_language)
    on conflict (platform, platform_id) do update set title = coalesce(excluded.title, items.title)
    returning id into v_id;
  end if;

  update public.items i
     set title            = coalesce(p_title, i.title),
         creator          = coalesce(p_creator, i.creator),
         duration_seconds = coalesce(p_duration_seconds, i.duration_seconds),
         language         = coalesce(p_language, i.language)
   where i.id = v_id
     and (p_title, p_creator, p_duration_seconds, p_language) is distinct from (i.title, i.creator, i.duration_seconds, i.language)
     and coalesce(p_title, p_creator, p_duration_seconds::text, p_language) is not null;

  insert into public.item_aliases (platform, platform_id, item_id)
  select p.platform, p.platform_id, v_id
    from (select p_platform as platform, p_platform_id as platform_id
          union
          select a ->> 'platform', a ->> 'platform_id' from jsonb_array_elements(coalesce(p_aliases, '[]'::jsonb)) a) p
   where not exists (select 1 from public.items i where i.platform = p.platform and i.platform_id = p.platform_id)
  on conflict (platform, platform_id) do nothing;

  return query select * from public.items i where i.id = v_id;
end $$;

-- Supabase grants execute on new public functions to every API role by default.
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.enqueue_entry(uuid, text, boolean)       to authenticated;
grant execute on function public.claim_next_entry(integer)                to authenticated;
grant execute on function public.save_entry_summary(uuid, jsonb, text)    to authenticated;
grant execute on function public.fail_entry(uuid, text)                   to authenticated;
grant execute on function public.search_library(text, text, integer, integer) to authenticated;
grant execute on function public.find_item(text, text)                    to service_role;
grant execute on function public.upsert_item(text, text, text, text, text, text, integer, text, jsonb) to service_role;
