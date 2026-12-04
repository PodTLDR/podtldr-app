-- Shared summaries: the same content is summarized once.
--
-- item_summaries   shared: at most one summary per item, the first one saved
--
-- When a user saves a summary of a public item, the server also stores it here.
-- The next user who adds the same item gets a copy in their own library entry
-- and nothing is queued for them. The copy is theirs: they can delete it or
-- replace it with their own run without touching anyone else's.
--
-- Who may write what
--   item_summaries: nobody who signs in, and no reading either. Only the server,
--   with the service role, after it has cut the summary to the page's limits.
--   The text still comes from one user's run, so every reader must treat it as
--   content from a stranger. library_entries.summary_source says which entries
--   hold such a copy.
--
-- Only the first contributor may replace a shared summary. A second user's run
-- never overwrites it, so one user cannot deface what others already rely on.

create table public.item_summaries (
  item_id        uuid primary key references public.items (id) on delete cascade,
  summary        jsonb not null check (jsonb_typeof(summary) = 'object' and pg_column_size(summary) <= 262144),
  -- Kept for replacing and for removal on request. Never returned to users.
  contributed_by uuid references auth.users (id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
create trigger item_summaries_touch before update on public.item_summaries for each row execute function public.touch_updated_at();

alter table public.item_summaries enable row level security;
revoke all on public.item_summaries from anon, authenticated;
grant all on public.item_summaries to service_role;
-- No policy: signed-in users cannot read or write this table at all.

alter table public.library_entries
  add column summary_source text check (summary_source in ('own', 'shared')),
  -- False when the user asked for a run of their own; such an entry is never
  -- filled from a shared summary.
  add column reuse_shared boolean not null default true;
update public.library_entries set summary_source = 'own' where summary is not null;

-- ---------------------------------------------------------------- functions the user calls

create or replace function public.enqueue_entry(p_item_id uuid, p_origin text, p_resummarize boolean default false)
returns jsonb language plpgsql set search_path = '' as $$
declare
  v_uid uuid := (select auth.uid());
  v_row public.library_entries;
  v_outcome text;
begin
  insert into public.library_entries (item_id, origin, reuse_shared)
  values (p_item_id, p_origin, not coalesce(p_resummarize, false))
  on conflict (user_id, item_id) do nothing
  returning * into v_row;

  if found then
    v_outcome := 'queued';
  else
    update public.library_entries e
       set state = 'queued', error = null, failed_at = null, claimed_at = null,
           lease_expires_at = null, requested_at = now(),
           reuse_shared = e.reuse_shared and not coalesce(p_resummarize, false)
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

-- p_source records whether the text is the caller's own run or a copy of the
-- shared summary. It describes the caller's own row only.
drop function public.save_entry_summary(uuid, jsonb, text);
create function public.save_entry_summary(p_item_id uuid, p_summary jsonb, p_origin text, p_source text default 'own')
returns setof public.library_entries language sql set search_path = '' as $$
  insert into public.library_entries (item_id, origin, state, summary, summarized_at, summary_source)
  values (p_item_id, p_origin, 'done', p_summary, now(), coalesce(p_source, 'own'))
  on conflict (user_id, item_id) do update
     set state = 'done', summary = excluded.summary, summarized_at = now(), summary_source = excluded.summary_source,
         error = null, failed_at = null, lease_expires_at = null
  returning *;
$$;
revoke all on function public.save_entry_summary(uuid, jsonb, text, text) from public, anon;
grant execute on function public.save_entry_summary(uuid, jsonb, text, text) to authenticated;

drop function public.search_library(text, text, integer, integer);
create function public.search_library(p_query text default null, p_rating text default null, p_limit integer default 20, p_offset integer default 0)
returns table (
  item_id uuid, platform text, platform_id text, canonical_url text, media_type text,
  title text, creator text, duration_seconds integer, language text,
  state text, origin text, rating text, bottom_line text,
  summarized_at timestamptz, summary_source text, total_count bigint
) language sql stable set search_path = '' as $$
  select i.id, i.platform, i.platform_id, i.canonical_url, i.media_type,
         coalesce(i.title, e.summary ->> 'title'),
         coalesce(i.creator, e.summary ->> 'creator'),
         coalesce(i.duration_seconds, case when jsonb_typeof(e.summary -> 'durationSeconds') = 'number'
                                           then (e.summary ->> 'durationSeconds')::numeric::integer end),
         coalesce(i.language, e.summary ->> 'language'),
         e.state, e.origin, e.summary ->> 'rating', e.summary ->> 'bottomLine',
         e.summarized_at, e.summary_source, count(*) over ()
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
revoke all on function public.search_library(text, text, integer, integer) from public, anon;
grant execute on function public.search_library(text, text, integer, integer) to authenticated;

-- ---------------------------------------------------------------- functions only the server calls

-- Store a summary as the shared one for its item. The first summary wins; after
-- that only the same contributor replaces it. Returns true when p_user's summary
-- is the shared one after the call.
create function public.share_summary(p_item_id uuid, p_summary jsonb, p_user uuid)
returns boolean language plpgsql set search_path = '' as $$
begin
  if p_user is null then
    return false;
  end if;
  insert into public.item_summaries (item_id, summary, contributed_by)
  values (p_item_id, p_summary, p_user)
  on conflict (item_id) do update set summary = excluded.summary
    where item_summaries.contributed_by = p_user;
  return found;
end $$;
revoke all on function public.share_summary(uuid, jsonb, uuid) from public, anon, authenticated;
grant execute on function public.share_summary(uuid, jsonb, uuid) to service_role;
