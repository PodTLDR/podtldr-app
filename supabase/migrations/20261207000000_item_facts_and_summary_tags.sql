-- Facts about an item that hold on any platform, and library filters on the
-- model-written topics and format.
--
-- items gains four facts the server looks up itself:
--   creator_id       the creator's id on the item's platform: a YouTube channel id,
--                    an Apple Podcasts or Spotify show id, or a podcast feed URL.
--                    Read it together with platform.
--   creator_url      a link to the channel or show
--   published_at     when the item came out
--   source_category  the platform's own category or genre, as the platform words it
--
-- As with title and creator, the summary may carry the same facts as the user's
-- own run saw them (creatorId, creatorUrl, publishedAt). Those fill the gaps for
-- that user only; they never reach the shared row.

alter table public.items
  add column creator_id      text check (char_length(creator_id) between 1 and 512),
  add column creator_url     text check (creator_url ~ '^https://' and char_length(creator_url) <= 2048),
  add column published_at    timestamptz,
  add column source_category text check (char_length(source_category) between 1 and 100);

-- Topics are matched whole: summary -> 'topics' ? 'llm agents'.
create index library_entries_topics_idx on public.library_entries using gin ((summary -> 'topics'));

-- ---------------------------------------------------------------- upsert_item, with the new facts

drop function public.upsert_item(text, text, text, text, text, text, integer, text, jsonb);

create function public.upsert_item(
  p_platform text, p_platform_id text, p_canonical_url text, p_media_type text,
  p_title text default null, p_creator text default null,
  p_duration_seconds integer default null, p_language text default null,
  p_aliases jsonb default '[]'::jsonb,
  p_creator_id text default null, p_creator_url text default null,
  p_published_at timestamptz default null, p_source_category text default null)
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
    insert into public.items (platform, platform_id, canonical_url, media_type, title, creator, duration_seconds, language,
                              creator_id, creator_url, published_at, source_category)
    values (p_platform, p_platform_id, p_canonical_url, p_media_type, p_title, p_creator, p_duration_seconds, p_language,
            p_creator_id, p_creator_url, p_published_at, p_source_category)
    on conflict (platform, platform_id) do update set title = coalesce(excluded.title, items.title)
    returning id into v_id;
  end if;

  -- New metadata fills in; it never blanks.
  update public.items i
     set title            = coalesce(p_title, i.title),
         creator          = coalesce(p_creator, i.creator),
         duration_seconds = coalesce(p_duration_seconds, i.duration_seconds),
         language         = coalesce(p_language, i.language),
         creator_id       = coalesce(p_creator_id, i.creator_id),
         creator_url      = coalesce(p_creator_url, i.creator_url),
         published_at     = coalesce(p_published_at, i.published_at),
         source_category  = coalesce(p_source_category, i.source_category)
   where i.id = v_id
     and (coalesce(p_title, i.title), coalesce(p_creator, i.creator),
          coalesce(p_duration_seconds, i.duration_seconds), coalesce(p_language, i.language),
          coalesce(p_creator_id, i.creator_id), coalesce(p_creator_url, i.creator_url),
          coalesce(p_published_at, i.published_at), coalesce(p_source_category, i.source_category))
         is distinct from
         (i.title, i.creator, i.duration_seconds, i.language,
          i.creator_id, i.creator_url, i.published_at, i.source_category);

  insert into public.item_aliases (platform, platform_id, item_id)
  select p.platform, p.platform_id, v_id
    from (select p_platform as platform, p_platform_id as platform_id
          union
          select a ->> 'platform', a ->> 'platform_id' from jsonb_array_elements(coalesce(p_aliases, '[]'::jsonb)) a) p
   where not exists (select 1 from public.items i where i.platform = p.platform and i.platform_id = p.platform_id)
  on conflict (platform, platform_id) do nothing;

  return query select * from public.items i where i.id = v_id;
end $$;

-- ---------------------------------------------------------------- search_library, with topic and format

drop function public.search_library(text, text, integer, integer);

-- The caller's library: entries that have a summary, newest first. Optional
-- case-insensitive text search over title, creator, bottom line, key ideas and
-- topics; optional exact rating, format and topic. total_count is the count
-- before paging.
create function public.search_library(
  p_query text default null, p_rating text default null, p_limit integer default 20, p_offset integer default 0,
  p_topic text default null, p_format text default null)
returns table (
  item_id uuid, platform text, platform_id text, canonical_url text, media_type text,
  title text, creator text, duration_seconds integer, language text,
  creator_id text, creator_url text, published_at text, source_category text,
  state text, origin text, rating text, bottom_line text, format text, topics jsonb,
  summarized_at timestamptz, total_count bigint
) language sql stable set search_path = '' as $$
  select i.id, i.platform, i.platform_id, i.canonical_url, i.media_type,
         coalesce(i.title, e.summary ->> 'title'),
         coalesce(i.creator, e.summary ->> 'creator'),
         coalesce(i.duration_seconds, case when jsonb_typeof(e.summary -> 'durationSeconds') = 'number'
                                           then (e.summary ->> 'durationSeconds')::numeric::integer end),
         coalesce(i.language, e.summary ->> 'language'),
         coalesce(i.creator_id, e.summary ->> 'creatorId'),
         coalesce(i.creator_url, e.summary ->> 'creatorUrl'),
         coalesce(to_char(i.published_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), e.summary ->> 'publishedAt'),
         i.source_category,
         e.state, e.origin, e.summary ->> 'rating', e.summary ->> 'bottomLine',
         e.summary ->> 'format',
         case when jsonb_typeof(e.summary -> 'topics') = 'array' then e.summary -> 'topics' else '[]'::jsonb end,
         e.summarized_at, count(*) over ()
    from public.library_entries e
    join public.items i on i.id = e.item_id
   where e.user_id = (select auth.uid())
     and e.summary is not null
     and (p_rating is null or e.summary ->> 'rating' = p_rating)
     and (p_format is null or e.summary ->> 'format' = p_format)
     and (p_topic is null or (e.summary -> 'topics') ? lower(p_topic))
     and (coalesce(p_query, '') = ''
          or concat_ws(' ', i.title, i.creator, e.summary ->> 'title', e.summary ->> 'creator',
                       e.summary ->> 'bottomLine',
                       -- key ideas and tags as plain words, not JSON: a search for a quote mark or comma finds nothing
                       (select string_agg(x #>> '{}', ' ') from jsonb_path_query(e.summary, '$.keyIdeas[*].idea') x),
                       case when jsonb_typeof(e.summary -> 'topics') = 'array'
                            then (select string_agg(t, ' ') from jsonb_array_elements_text(e.summary -> 'topics') t) end)
             ilike '%' || replace(replace(replace(p_query, '\', '\\'), '%', '\%'), '_', '\_') || '%')
   order by e.summarized_at desc, e.id
   limit greatest(1, least(coalesce(p_limit, 20), 50))
  offset greatest(0, coalesce(p_offset, 0));
$$;

revoke execute on function public.upsert_item(text, text, text, text, text, text, integer, text, jsonb, text, text, timestamptz, text) from public, anon, authenticated;
revoke execute on function public.search_library(text, text, integer, integer, text, text) from public, anon;
grant execute on function public.search_library(text, text, integer, integer, text, text) to authenticated;
grant execute on function public.upsert_item(text, text, text, text, text, text, integer, text, jsonb, text, text, timestamptz, text) to service_role;
