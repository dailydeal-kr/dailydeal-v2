-- ============================================================================
-- 오늘의 득템(Daily Deal) 2단계 — Supabase / PostgreSQL 스키마 (실사용 DDL)
-- ----------------------------------------------------------------------------
-- 대상: Supabase Free (PostgreSQL 15+) 프로젝트의 SQL Editor / psql
-- 상태: 2단계 설계 산출물. 이 파일은 아직 어떤 실제 DB에도 적용하지 않았습니다.
-- 적용 순서: 이 파일 실행 → site_settings/products 초기 적재 → RLS 확인
--
-- 핵심 원칙(작업지시서 2·6·7·8·9·13·14·15·16·17·18절)
--   1. 가격·재고 확인 실패 시 기존 확인 시각(last_*_verified_at)을 덮어쓰지 않는다.
--   2. 명시적 품절(verified_sold_out)·판매 종료만 즉시 숨기고,
--      재고 미확인(unverified_*)은 별도 상태·플래그로 분리한다.
--   3. 조건부 할인(conditional_only)은 일반 판매가와 분리한다.
--   4. 무신사 하트 수(musinsa_heart_count)와 자체 찜(self_like_count)을 구분한다.
--   5. 비회원 찜은 익명 기기 토큰 '해시'만 저장하고, IP 원문은 저장하지 않는다.
--   6. 공개(anon)는 공개 뷰 + 제한된 RPC(찜/클릭)만 가능, 관리 테이블은
--      authenticated + app_metadata.role='admin' 클레임만 접근한다.
-- ============================================================================

create extension if not exists pgcrypto;

-- ----------------------------------------------------------------------------
-- 0. 공통 함수
-- ----------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- 관리자 판별: Supabase JWT의 app_metadata.role = 'admin'
-- (운영자 계정은 Supabase Auth에서 app_metadata.role 을 admin 으로 지정한다)
create or replace function public.is_admin()
returns boolean
language sql
stable
as $$
  select coalesce((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin', false);
$$;

-- ----------------------------------------------------------------------------
-- 1. products — 상품 마스터 (작업지시서 13절 필드 전체)
-- ----------------------------------------------------------------------------
create table if not exists public.products (
  id                         uuid primary key default gen_random_uuid(),
  source_type                text not null default 'musinsa'
                             check (source_type in ('musinsa', 'coupang_api', 'naver', 'official_brand', 'manual')),
  external_id                text not null,
  seller                     text not null default '무신사',
  brand                      text,
  name                       text not null,
  model_name                 text,
  sku                        text,                                    -- 품번
  gender                     text not null default 'unknown'
                             check (gender in ('men', 'women', 'unisex', 'unknown')),
  category                   text,
  category_group             text not null default 'unknown'
                             check (category_group in ('clothing', 'shoes', 'bag', 'accessories', 'other', 'unknown')),

  -- 가격: 정상가 / 일반 판매가 / 조건부 판매가 / 할인율 / 할인 조건
  normal_price               integer check (normal_price >= 0),
  sale_price                 integer check (sale_price >= 0),
  list_sale_price            integer check (list_sale_price >= 0),     -- 화면 salePrice 와 finalPrice 가 다를 때 참고값
  conditional_price          integer check (conditional_price >= 0),
  conditional_discount_rate  numeric(5,2) check (conditional_discount_rate between 0 and 100),
  discount_rate              numeric(5,2) check (discount_rate between 0 and 100),
  discount_condition         text,

  -- 링크·이미지·라이선스
  source_url                 text,
  affiliate_url              text,
  affiliate_status           text not null default 'none'
                             check (affiliate_status in ('none', 'pending', 'approved', 'rejected', 'ended')),
  image_url                  text,
  image_license_status       text not null default 'unverified'
                             check (image_license_status in ('unverified', 'permission_required', 'approved', 'owned', 'public_domain', 'removed')),

  -- 인기도 지표 (무신사 공개값 vs 자체 찜 분리)
  musinsa_heart_count        integer check (musinsa_heart_count >= 0),
  musinsa_heart_display      text,                                    -- 화면 표시 원문(예: '9.5천')
  self_like_count            integer not null default 0 check (self_like_count >= 0),
  rating                     numeric(2,1) check (rating between 0 and 5),
  review_count               integer check (review_count >= 0),
  public_sales_display       text,                                    -- 공개된 판매량 표시 원문(예: '3.1만개')
  views_display              text,
  viewers_now                integer check (viewers_now >= 0),        -- 현재 보고 있는 사람 수
  buyers_now                 integer check (buyers_now >= 0),         -- 현재 구매 중인 사람 수
  purchase_interest          numeric(6,2)
                             generated always as (
                               case
                                 when viewers_now is not null and viewers_now > 0 and buyers_now is not null
                                 then round((buyers_now::numeric / viewers_now::numeric) * 100, 2)
                                 else null
                               end
                             ) stored,                                -- 구매 중 ÷ 보는 중 × 100 (전환율 아님)
  ranking_rank               integer check (ranking_rank > 0),
  ranking_checked_at         timestamptz,

  -- 옵션·재고·판매 상태
  all_sizes                  text[],
  available_sizes            text[],
  sold_out_sizes             text[],
  color_stock                jsonb not null default '{}'::jsonb,
  sale_status                text not null default 'unknown'
                             check (sale_status in ('on_sale', 'sold_out', 'ended', 'unknown')),
  buy_button_enabled         boolean,
  price_check_status         text not null
                             check (price_check_status in ('verified', 'unverified_error', 'unverified_blocked', 'conditional_only')),
  stock_check_status         text not null default 'unverified_pending'
                             check (stock_check_status in (
                               'verified_available', 'verified_limited', 'verified_sold_out', 'verified_largest_only',
                               'unverified_blocked', 'unverified_error', 'unverified_pending'
                             )),
  largest_size_only          boolean not null default false,
  is_restock                 boolean not null default false,
  is_restock_confirmed       boolean not null default false,          -- 1451636 등 재입고 확인 규칙
  restock_review_required    boolean not null default false,

  -- 확인·등록 시각 (실패 시 덮어쓰지 않음)
  last_price_verified_at     timestamptz,
  last_stock_verified_at     timestamptz,
  first_listed_at            timestamptz not null default now(),
  last_seen_at               timestamptz,
  relisted_at                timestamptz,

  -- 운영
  exclude_reason             text,
  groups                     text[] not null default '{}'
                             check (groups <@ array['ultra_deal', 'purchase_popular', 'ranking_under_50k', 'conditional']::text[]),
  is_visible                 boolean not null default true,
  is_new                     boolean not null default false,
  sort_order                 integer not null default 0,
  labels                     text[] not null default '{}',
  data_source                text,
  raw_source_note            text,
  evidence_screenshot        text,
  note                       text,
  created_at                 timestamptz not null default now(),
  updated_at                 timestamptz not null default now(),
  constraint products_source_external_key unique (source_type, external_id)
);

comment on table public.products is '상품 마스터. (source_type, external_id) 유니크로 중복 등록 방지. 실패한 검증은 last_*_verified_at 을 덮어쓰지 않고 상태만 바꾼다.';
comment on column public.products.stock_check_status is 'verified_available | verified_limited | verified_sold_out | verified_largest_only | unverified_blocked | unverified_error | unverified_pending';
comment on column public.products.price_check_status is 'verified | unverified_error | unverified_blocked | conditional_only';
comment on column public.products.image_license_status is 'unverified | permission_required | approved | owned | public_domain | removed — approved 전에는 공개 화면에서 실제 이미지 미게시';
comment on column public.products.groups is '초특가(ultra_deal) / 구매 인기(purchase_popular) / 5만원 이하 랭킹(ranking_under_50k) / 조건부(conditional)';
comment on column public.products.purchase_interest is '구매 관심도 = buyers_now / viewers_now * 100. 실제 결제 전환율·판매량 아님';
comment on column public.products.self_like_count is '오늘의 득템 자체 찜 횟수(트리거로 product_likes 와 동기화). musinsa_heart_count 와 별개';

-- ----------------------------------------------------------------------------
-- 2. product_variants — 옵션(사이즈/색상)별 재고
-- ----------------------------------------------------------------------------
create table if not exists public.product_variants (
  id               bigint generated always as identity primary key,
  product_id       uuid not null references public.products(id) on delete cascade,
  option_label     text not null,
  color            text,
  size             text,
  status           text not null default 'unknown'
                   check (status in ('available', 'sold_out', 'restock_notice', 'unknown')),
  remaining_count  integer check (remaining_count >= 0),              -- 화면 'N개 남음'
  restock_notice   boolean,
  delivery_note    text,
  note             text,
  checked_at       timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint product_variants_product_option_key unique (product_id, option_label)
);

comment on table public.product_variants is '옵션별 재고. 사이즈별 구매 가능/품절/재입고 알림/남은 수량/확인 시각을 보관한다.';

-- ----------------------------------------------------------------------------
-- 3. price_history — 가격 변동 이력
-- ----------------------------------------------------------------------------
create table if not exists public.price_history (
  id                  bigint generated always as identity primary key,
  product_id          uuid not null references public.products(id) on delete cascade,
  observed_at         timestamptz not null,
  normal_price        integer,
  sale_price          integer,
  conditional_price   integer,
  discount_rate       numeric(5,2),
  price_check_status  text not null
                      check (price_check_status in ('verified', 'unverified_error', 'unverified_blocked', 'conditional_only')),
  source_note         text,
  created_at          timestamptz not null default now()
);

comment on table public.price_history is '가격 변동 이력. 과거 가격과 현재 가격 비교용.';

-- ----------------------------------------------------------------------------
-- 4. collection_runs — 수집/갱신 실행 기록
-- ----------------------------------------------------------------------------
create table if not exists public.collection_runs (
  id                        uuid primary key default gen_random_uuid(),
  started_at                timestamptz not null default now(),
  finished_at               timestamptz,
  run_type                  text not null default 'manual' check (run_type in ('scheduled', 'manual', 'backfill')),
  trigger_source            text,
  status                    text not null default 'failed' check (status in ('complete', 'partial', 'failed')),
  scanned_count             integer not null default 0,               -- 실제 조사 상품 수
  candidate_count           integer not null default 0,               -- 신규 후보 상품 수
  price_verified_count      integer not null default 0,
  stock_verified_count      integer not null default 0,
  unverified_stock_count    integer not null default 0,               -- 갱신 상태와 별도로 기록
  saved_count               integer not null default 0,
  duplicate_excluded_count  integer not null default 0,
  ranking_scope             text,                                    -- 예: '섹션199 전체 1~203위'
  new_count                 integer not null default 0,
  kept_count                integer not null default 0,
  price_down_count          integer not null default 0,
  price_up_count            integer not null default 0,
  sold_out_hidden_count     integer not null default 0,
  ended_hidden_count        integer not null default 0,
  criteria_removed_count    integer not null default 0,
  restocked_count           integer not null default 0,
  price_unverified_count    integer not null default 0,
  stock_unverified_count    integer not null default 0,
  error_summary             text,
  report                    jsonb not null default '{}'::jsonb,       -- 20절 운영 보고 원문(JSON)
  created_at                timestamptz not null default now()
);

comment on table public.collection_runs is '매일 자동 갱신 실행 기록. status: complete(세 그룹 검증·저장 성공) / partial(일부만 성공) / failed(필수 접근·검증 실패). unverified_stock_count 는 status 와 별도.';

-- ----------------------------------------------------------------------------
-- 5. run_item_diffs — 실행별 상품 차이
-- ----------------------------------------------------------------------------
create table if not exists public.run_item_diffs (
  id           bigint generated always as identity primary key,
  run_id       uuid not null references public.collection_runs(id) on delete cascade,
  product_id   uuid references public.products(id) on delete set null,
  source_type  text not null default 'musinsa',
  external_id  text,
  diff_type    text not null
               check (diff_type in (
                 'new', 'kept', 'price_down', 'price_up', 'sold_out_hidden', 'ended_hidden',
                 'criteria_removed', 'restocked', 'price_unverified', 'stock_unverified'
               )),
  before_state jsonb,
  after_state  jsonb,
  note         text,
  created_at   timestamptz not null default now()
);

comment on table public.run_item_diffs is '실행별 상품 변화: new·kept·price_down·price_up·sold_out_hidden·ended_hidden·criteria_removed·restocked·price_unverified·stock_unverified';

-- ----------------------------------------------------------------------------
-- 6. daily_snapshots — 매일 상품 목록 스냅샷
-- ----------------------------------------------------------------------------
create table if not exists public.daily_snapshots (
  id                 bigint generated always as identity primary key,
  snapshot_date      date not null,
  captured_at        timestamptz not null default now(),
  group_key          text not null check (group_key in ('ultra_deal', 'purchase_popular', 'ranking_under_50k', 'conditional')),
  product_id         uuid not null references public.products(id) on delete cascade,
  rank_in_group      integer,
  collection_run_id  uuid references public.collection_runs(id) on delete set null,
  payload            jsonb not null default '{}'::jsonb,
  created_at         timestamptz not null default now(),
  constraint daily_snapshots_unique_key unique (snapshot_date, group_key, product_id)
);

comment on table public.daily_snapshots is '매일의 그룹별 상품 목록 스냅샷. 그날 공개 화면의 근거가 된다.';

-- ----------------------------------------------------------------------------
-- 7. blocked_products — 금지 상품 ID
-- ----------------------------------------------------------------------------
create table if not exists public.blocked_products (
  id           bigint generated always as identity primary key,
  source_type  text not null default 'musinsa',
  external_id  text not null,
  reason       text not null,
  blocked_by   uuid default auth.uid(),
  is_active    boolean not null default true,
  created_at   timestamptz not null default now(),
  released_at  timestamptz
);

create unique index if not exists blocked_products_active_key
  on public.blocked_products (source_type, external_id)
  where is_active;

comment on table public.blocked_products is '운영자가 지정한 금지 상품 ID. 활성 행은 products.is_visible=false, exclude_reason=blocked_product 로 반영된다(트리거).';

-- ----------------------------------------------------------------------------
-- 8. affiliate_links — 제휴 링크 관리 (일반 URL vs 제휴 URL 구분)
-- ----------------------------------------------------------------------------
create table if not exists public.affiliate_links (
  id                     bigint generated always as identity primary key,
  product_id             uuid references public.products(id) on delete cascade,
  source_type            text not null default 'musinsa',
  external_id            text,
  program                text not null default 'none'
                         check (program in ('none', 'musinsa_curator', 'coupang_partners', 'naver_shopping', 'youtube_shopping', 'other')),
  general_url            text,                                       -- 일반 상품 링크
  affiliate_url          text,                                       -- 제휴 수익이 발생하는 링크
  status                 text not null default 'pending'
                         check (status in ('none', 'pending', 'approved', 'rejected', 'ended')),
  commission_rate        numeric(5,2) check (commission_rate between 0 and 100),
  commission_cap_note    text,                                       -- 상품별 최대 수수료 한도 메모
  attribution_window_note text,                                      -- 수익 인정 기간 메모
  disclosure_text        text,                                       -- 경제적 이해관계 문구
  valid_from             date,
  valid_until            date,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now(),
  constraint affiliate_links_product_program_key unique (product_id, program)
);

comment on table public.affiliate_links is '제휴 링크 관리. 승인(approved) 전에는 affiliate_url 을 공개 화면에 노출하지 않는다.';

-- ----------------------------------------------------------------------------
-- 9. site_settings — 임계값·정렬·수집 시각·배너 문구
-- ----------------------------------------------------------------------------
create table if not exists public.site_settings (
  setting_key  text primary key check (setting_key <> ''),
  value        jsonb not null,
  description  text,
  is_public    boolean not null default false,                       -- true 인 항목만 v_public_settings 로 공개
  updated_by   uuid default auth.uid(),
  updated_at   timestamptz not null default now()
);

comment on table public.site_settings is '운영 설정(key → jsonb). is_public=true 항목(대가성 문구·배너·이미지 표시 모드 등)만 공개 뷰로 노출.';

-- ----------------------------------------------------------------------------
-- 10. product_likes — 비회원 찜 (익명 기기 토큰 해시 + 상품 유니크)
-- ----------------------------------------------------------------------------
create table if not exists public.product_likes (
  id                 bigint generated always as identity primary key,
  product_id         uuid not null references public.products(id) on delete cascade,
  device_token_hash  text not null check (char_length(device_token_hash) between 16 and 128),
  created_at         timestamptz not null default now(),
  constraint product_likes_product_device_key unique (product_id, device_token_hash)
);

comment on table public.product_likes is '비회원 찜. 기기 토큰은 해시(SHA-256 등)만 저장하고, (product_id, 해시) 유니크로 중복을 막는다. IP·이름·이메일 저장 없음.';

-- ----------------------------------------------------------------------------
-- 11. outbound_click_events — 방문·무신사 이동 클릭 이벤트 (IP 원문 금지)
-- ----------------------------------------------------------------------------
create table if not exists public.outbound_click_events (
  id             bigint generated always as identity primary key,
  product_id     uuid references public.products(id) on delete set null,
  event_type     text not null default 'outbound_click'
                 check (event_type in ('page_view', 'product_view', 'outbound_click', 'share_click')),
  channel        text,
  utm_source     text,
  utm_medium     text,
  utm_campaign   text,
  utm_content    text,
  device_type    text not null default 'unknown' check (device_type in ('mobile', 'pc', 'tablet', 'unknown')),
  landing_path   text,
  referrer_host  text,
  session_hash   text,                                               -- 익명 세션 해시 (IP 원문 저장 금지)
  created_at     timestamptz not null default now()
);

comment on table public.outbound_click_events is '방문·상품 조회·무신사 이동 클릭 이벤트. IP 주소 원문은 저장하지 않는다(Worker에서 해시/제외). anon은 RPC(api_record_click)로만 Insert.';

-- ----------------------------------------------------------------------------
-- 12. ad_campaigns — 광고 캠페인 (비용·노출·클릭·제휴수익·순수익)
-- ----------------------------------------------------------------------------
create table if not exists public.ad_campaigns (
  id                     bigint generated always as identity primary key,
  channel                text not null,                              -- daangn / youtube / youtube_shorts / naver_blog ...
  campaign_name          text not null,
  started_on             date,
  ended_on               date,
  spend_krw              integer not null default 0 check (spend_krw >= 0),
  impressions            integer check (impressions >= 0),
  clicks                 integer check (clicks >= 0),
  ctr                    numeric(8,3)
                         generated always as (
                           case when impressions is not null and impressions > 0 and clicks is not null
                                then round((clicks::numeric / impressions::numeric) * 100, 3) else null end
                         ) stored,
  cpc_krw                numeric(12,2)
                         generated always as (
                           case when clicks is not null and clicks > 0
                                then round(spend_krw::numeric / clicks::numeric, 2) else null end
                         ) stored,
  site_visits            integer check (site_visits >= 0),
  outbound_clicks        integer check (outbound_clicks >= 0),
  affiliate_revenue_krw  integer check (affiliate_revenue_krw >= 0),  -- 미확인이면 null (0 아님)
  net_profit_krw         numeric(12,2)
                         generated always as (
                           case when affiliate_revenue_krw is not null
                                then affiliate_revenue_krw::numeric - spend_krw::numeric else null end
                         ) stored,
  notes                  text,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now()
);

comment on table public.ad_campaigns is '채널별 광고비·노출·클릭·방문·무신사 이동·제휴 수익. 확인되지 않은 구매/매출은 추정해 넣지 않는다(null 유지).';

-- ----------------------------------------------------------------------------
-- 13. analytics_daily_summary — 일별 집계 요약
-- ----------------------------------------------------------------------------
create table if not exists public.analytics_daily_summary (
  id                  bigint generated always as identity primary key,
  summary_date        date not null unique,
  visitors            integer not null default 0,
  unique_visitors     integer,
  page_views          integer not null default 0,
  new_visitors        integer,
  returning_visitors  integer,
  avg_session_seconds integer,
  product_views       integer not null default 0,
  likes_count         integer not null default 0,
  outbound_clicks     integer not null default 0,
  mobile_ratio        numeric(5,2),
  source_breakdown    jsonb not null default '{}'::jsonb,
  top_viewed          jsonb not null default '[]'::jsonb,
  top_liked           jsonb not null default '[]'::jsonb,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

comment on table public.analytics_daily_summary is '17절 방문자·광고 효과 지표의 일별 요약. Worker/배치가 outbound_click_events 를 집계해 채운다.';

-- ----------------------------------------------------------------------------
-- 14. admin_audit_logs — 관리자 작업 이력
-- ----------------------------------------------------------------------------
create table if not exists public.admin_audit_logs (
  id            bigint generated always as identity primary key,
  actor_id      uuid default auth.uid(),
  actor_role    text,
  action        text not null,
  target_table  text,
  target_id     text,
  detail        jsonb not null default '{}'::jsonb,
  created_at    timestamptz not null default now()
);

comment on table public.admin_audit_logs is '관리자 작업·설정 변경·수동 검증 반영 이력.';

-- ----------------------------------------------------------------------------
-- 인덱스
-- ----------------------------------------------------------------------------
create index if not exists products_visible_sort_idx        on public.products (is_visible, sort_order);
create index if not exists products_groups_gin_idx          on public.products using gin (groups);
create index if not exists products_stock_status_idx        on public.products (stock_check_status);
create index if not exists products_price_status_idx        on public.products (price_check_status);
create index if not exists products_last_stock_idx          on public.products (last_stock_verified_at desc nulls last);
create index if not exists products_last_price_idx          on public.products (last_price_verified_at desc nulls last);
create index if not exists products_ranking_idx             on public.products (ranking_rank);
create index if not exists product_variants_product_idx     on public.product_variants (product_id);
create index if not exists price_history_product_time_idx   on public.price_history (product_id, observed_at desc);
create index if not exists collection_runs_started_idx      on public.collection_runs (started_at desc);
create index if not exists collection_runs_status_idx       on public.collection_runs (status);
create index if not exists run_item_diffs_run_idx           on public.run_item_diffs (run_id);
create index if not exists run_item_diffs_product_idx       on public.run_item_diffs (product_id);
create index if not exists daily_snapshots_date_group_idx   on public.daily_snapshots (snapshot_date desc, group_key);
create index if not exists affiliate_links_product_idx      on public.affiliate_links (product_id);
create index if not exists affiliate_links_status_idx       on public.affiliate_links (status);
create index if not exists product_likes_device_idx         on public.product_likes (device_token_hash);
create index if not exists outbound_click_events_time_idx   on public.outbound_click_events (created_at desc);
create index if not exists outbound_click_events_product_idx on public.outbound_click_events (product_id);
create index if not exists outbound_click_events_type_idx   on public.outbound_click_events (event_type);
create index if not exists outbound_click_events_source_idx on public.outbound_click_events (utm_source);
create index if not exists ad_campaigns_channel_idx         on public.ad_campaigns (channel, started_on desc);
create index if not exists admin_audit_logs_time_idx        on public.admin_audit_logs (created_at desc);

-- ----------------------------------------------------------------------------
-- 트리거
-- ----------------------------------------------------------------------------
drop trigger if exists trg_products_updated_at on public.products;
create trigger trg_products_updated_at
  before update on public.products
  for each row execute function public.set_updated_at();

drop trigger if exists trg_product_variants_updated_at on public.product_variants;
create trigger trg_product_variants_updated_at
  before update on public.product_variants
  for each row execute function public.set_updated_at();

drop trigger if exists trg_affiliate_links_updated_at on public.affiliate_links;
create trigger trg_affiliate_links_updated_at
  before update on public.affiliate_links
  for each row execute function public.set_updated_at();

drop trigger if exists trg_site_settings_updated_at on public.site_settings;
create trigger trg_site_settings_updated_at
  before update on public.site_settings
  for each row execute function public.set_updated_at();

drop trigger if exists trg_ad_campaigns_updated_at on public.ad_campaigns;
create trigger trg_ad_campaigns_updated_at
  before update on public.ad_campaigns
  for each row execute function public.set_updated_at();

drop trigger if exists trg_analytics_daily_summary_updated_at on public.analytics_daily_summary;
create trigger trg_analytics_daily_summary_updated_at
  before update on public.analytics_daily_summary
  for each row execute function public.set_updated_at();

-- 자체 찜 수 동기화: product_likes 변경 → products.self_like_count 재계산
create or replace function public.sync_self_like_count()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_product_id uuid;
begin
  v_product_id := coalesce(new.product_id, old.product_id);
  update public.products p
     set self_like_count = (select count(*) from public.product_likes l where l.product_id = v_product_id),
         updated_at = now()
   where p.id = v_product_id;
  return coalesce(new, old);
end;
$$;

drop trigger if exists trg_product_likes_sync on public.product_likes;
create trigger trg_product_likes_sync
  after insert or delete on public.product_likes
  for each row execute function public.sync_self_like_count();

-- 금지 상품 ID → 상품 비노출 반영
create or replace function public.apply_blocked_product()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.is_active then
    update public.products p
       set is_visible = false,
           exclude_reason = coalesce(p.exclude_reason, 'blocked_product'),
           updated_at = now()
     where p.source_type = new.source_type
       and p.external_id = new.external_id;
  end if;
  return new;
end;
$$;

drop trigger if exists trg_blocked_products_apply on public.blocked_products;
create trigger trg_blocked_products_apply
  after insert or update on public.blocked_products
  for each row execute function public.apply_blocked_product();

-- ----------------------------------------------------------------------------
-- 공개 뷰
--   v_public_catalog : 명시적 품절·판매종료·비노출·금지·차단 제외, 미확인 분리 플래그 포함
--   v_public_settings: is_public=true 설정만
-- ----------------------------------------------------------------------------
create or replace view public.v_public_catalog
with (security_invoker = on) as
select
  p.id,
  p.source_type,
  p.external_id,
  p.seller,
  p.brand,
  p.name,
  p.model_name,
  p.sku,
  p.gender,
  p.category,
  p.category_group,
  p.normal_price,
  p.sale_price,
  p.conditional_price,
  p.conditional_discount_rate,
  p.discount_rate,
  p.discount_condition,
  p.source_url,
  case when p.affiliate_status = 'approved' then p.affiliate_url else null end as public_affiliate_url,
  p.affiliate_status,
  p.image_url,
  p.image_license_status,
  p.musinsa_heart_count,
  p.musinsa_heart_display,
  p.self_like_count,
  p.rating,
  p.review_count,
  p.public_sales_display,
  p.views_display,
  p.viewers_now,
  p.buyers_now,
  p.purchase_interest,
  p.ranking_rank,
  p.ranking_checked_at,
  p.all_sizes,
  p.available_sizes,
  p.sold_out_sizes,
  p.color_stock,
  p.sale_status,
  p.buy_button_enabled,
  p.price_check_status,
  p.stock_check_status,
  p.largest_size_only,
  p.is_restock,
  p.is_restock_confirmed,
  p.restock_review_required,
  p.last_price_verified_at,
  p.last_stock_verified_at,
  p.first_listed_at,
  p.last_seen_at,
  p.groups,
  p.is_new,
  p.sort_order,
  p.labels,
  p.note,
  p.data_source,
  (p.stock_check_status in ('unverified_pending', 'unverified_error', 'unverified_blocked')) as is_stock_unverified,
  (p.price_check_status = 'conditional_only') as is_conditional,
  case
    when p.last_stock_verified_at is null then 'unknown'
    when (p.last_stock_verified_at at time zone 'Asia/Seoul')::date = (now() at time zone 'Asia/Seoul')::date then 'today'
    when (p.last_stock_verified_at at time zone 'Asia/Seoul')::date = (now() at time zone 'Asia/Seoul')::date - 1 then 'previous_day'
    else 'stale'
  end as freshness
from public.products p
where p.is_visible = true
  and p.exclude_reason is null
  and p.sale_status not in ('sold_out', 'ended')
  and p.stock_check_status not in ('verified_sold_out', 'verified_largest_only', 'unverified_blocked')
  and p.price_check_status <> 'unverified_blocked';

comment on view public.v_public_catalog is '공개 화면/API 용 상품 뷰. 명시적 품절·판매 종료·비노출·차단 제외. 재고 미확인은 is_stock_unverified 플래그와 stock_check_status 로 분리.';

create or replace view public.v_public_settings
with (security_invoker = on) as
select s.setting_key, s.value, s.description, s.updated_at
from public.site_settings s
where s.is_public = true;

comment on view public.v_public_settings is '공개 가능한 설정(대가성 문구, 배너 문구, 이미지 표시 모드 등)만 노출.';

-- ----------------------------------------------------------------------------
-- RPC 함수 — anon 은 이 함수들로만 쓰기를 한다
-- ----------------------------------------------------------------------------

-- 비회원 찜 토글: 해시 토큰 + 상품 유니크 + 공개 상품만 허용
create or replace function public.api_toggle_like(
  p_product_id        uuid,
  p_device_token_hash text,
  p_liked             boolean
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_count integer;
  v_visible boolean;
begin
  if p_device_token_hash is null or char_length(p_device_token_hash) < 16 or char_length(p_device_token_hash) > 128 then
    return jsonb_build_object('ok', false, 'error', 'invalid_device_token_hash');
  end if;

  select (p.is_visible and p.exclude_reason is null
          and p.stock_check_status not in ('verified_sold_out', 'verified_largest_only', 'unverified_blocked')
          and p.price_check_status <> 'unverified_blocked')
    into v_visible
    from public.products p
   where p.id = p_product_id;

  if v_visible is null or v_visible = false then
    return jsonb_build_object('ok', false, 'error', 'product_not_public');
  end if;

  if p_liked then
    insert into public.product_likes (product_id, device_token_hash)
    values (p_product_id, p_device_token_hash)
    on conflict (product_id, device_token_hash) do nothing;
  else
    delete from public.product_likes
     where product_id = p_product_id
       and device_token_hash = p_device_token_hash;
  end if;

  select count(*) into v_count from public.product_likes where product_id = p_product_id;

  return jsonb_build_object('ok', true, 'product_id', p_product_id, 'liked', p_liked, 'self_like_count', v_count);
end;
$$;

-- 내 찜 목록 (기기 해시 기준, 상품 ID 만 반환)
create or replace function public.api_my_likes(p_device_token_hash text)
returns table (product_id uuid)
language sql
stable
security definer
set search_path = public
as $$
  select l.product_id
    from public.product_likes l
   where l.device_token_hash = p_device_token_hash
     and char_length(p_device_token_hash) between 16 and 128;
$$;

-- 방문·클릭 이벤트 기록 (IP 원문 없음)
create or replace function public.api_record_click(
  p_product_id   uuid,
  p_event_type   text,
  p_utm_source   text,
  p_utm_medium   text,
  p_utm_campaign text,
  p_device_type  text,
  p_landing_path text
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_id bigint;
  v_event text;
begin
  v_event := coalesce(p_event_type, 'outbound_click');
  if v_event not in ('page_view', 'product_view', 'outbound_click', 'share_click') then
    return jsonb_build_object('ok', false, 'error', 'invalid_event_type');
  end if;

  insert into public.outbound_click_events (
    product_id, event_type, channel, utm_source, utm_medium, utm_campaign, device_type, landing_path
  ) values (
    p_product_id,
    v_event,
    left(coalesce(p_utm_source, 'direct'), 64),
    left(p_utm_source, 80),
    left(p_utm_medium, 80),
    left(p_utm_campaign, 80),
    case when p_device_type in ('mobile', 'pc', 'tablet') then p_device_type else 'unknown' end,
    left(p_landing_path, 200)
  )
  returning id into v_id;

  return jsonb_build_object('ok', true, 'event_id', v_id);
end;
$$;

revoke all on function public.api_toggle_like(uuid, text, boolean) from public;
revoke all on function public.api_my_likes(text) from public;
revoke all on function public.api_record_click(uuid, text, text, text, text, text, text) from public;

-- ----------------------------------------------------------------------------
-- RLS (Row Level Security)
-- ----------------------------------------------------------------------------
alter table public.products              enable row level security;
alter table public.product_variants      enable row level security;
alter table public.price_history         enable row level security;
alter table public.collection_runs       enable row level security;
alter table public.run_item_diffs        enable row level security;
alter table public.daily_snapshots       enable row level security;
alter table public.blocked_products      enable row level security;
alter table public.affiliate_links       enable row level security;
alter table public.site_settings         enable row level security;
alter table public.product_likes         enable row level security;
alter table public.outbound_click_events enable row level security;
alter table public.ad_campaigns          enable row level security;
alter table public.analytics_daily_summary enable row level security;
alter table public.admin_audit_logs      enable row level security;

-- products: 공개 행(노출·비차단·비품절)만 anon/authenticated 조회, 관리자만 전체 조작
drop policy if exists products_public_read on public.products;
create policy products_public_read
  on public.products
  for select
  to anon, authenticated
  using (
    is_visible = true
    and exclude_reason is null
    and sale_status not in ('sold_out', 'ended')
    and stock_check_status not in ('verified_sold_out', 'verified_largest_only', 'unverified_blocked')
    and price_check_status <> 'unverified_blocked'
  );

drop policy if exists products_admin_all on public.products;
create policy products_admin_all
  on public.products
  for all
  to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- site_settings: is_public=true 행만 공개 조회, 관리자만 전체 조작
drop policy if exists site_settings_public_read on public.site_settings;
create policy site_settings_public_read
  on public.site_settings
  for select
  to anon, authenticated
  using (is_public = true);

drop policy if exists site_settings_admin_all on public.site_settings;
create policy site_settings_admin_all
  on public.site_settings
  for all
  to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- 관리자 전용 테이블: authenticated + is_admin() 만 모든 조작
do $$
declare
  t text;
  admin_tables text[] := array[
    'product_variants', 'price_history', 'collection_runs', 'run_item_diffs', 'daily_snapshots',
    'blocked_products', 'affiliate_links', 'product_likes', 'outbound_click_events',
    'ad_campaigns', 'analytics_daily_summary', 'admin_audit_logs'
  ];
begin
  foreach t in array admin_tables loop
    execute format('drop policy if exists %I on public.%I', t || '_admin_all', t);
    execute format(
      'create policy %I on public.%I for all to authenticated using (public.is_admin()) with check (public.is_admin())',
      t || '_admin_all', t
    );
  end loop;
end;
$$;

-- ----------------------------------------------------------------------------
-- 권한 (Supabase roles)
--   anon: 공개 뷰 SELECT + 제한 RPC 실행만
--   authenticated: 테이블 접근은 RLS(is_admin)로 제한, 공개 뷰 SELECT 가능
-- ----------------------------------------------------------------------------
grant usage on schema public to anon, authenticated;

revoke all on all tables in schema public from anon;
revoke all on all tables in schema public from authenticated;

grant select on public.products to anon, authenticated;
grant select on public.site_settings to anon, authenticated;
grant select on public.v_public_catalog to anon, authenticated;
grant select on public.v_public_settings to anon, authenticated;

grant select, insert, update, delete on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;

grant execute on function public.api_toggle_like(uuid, text, boolean) to anon, authenticated;
grant execute on function public.api_my_likes(text) to anon, authenticated;
grant execute on function public.api_record_click(uuid, text, text, text, text, text, text) to anon, authenticated;
grant execute on function public.is_admin() to anon, authenticated;

-- anon 은 product_likes / outbound_click_events 에 직접 접근하지 못한다(RPC security definer 로만 기록).
-- service_role(Worker 서버)은 RLS 를 우회하므로 서버 코드에서만 사용하고 브라우저에 노출하지 않는다.

-- ----------------------------------------------------------------------------
-- 초기 설정 예시 (실제 적용 시 값 조정 — 주석 처리된 INSERT 는 예시)
-- ----------------------------------------------------------------------------
-- insert into public.site_settings (setting_key, value, description, is_public) values
--   ('public.affiliate_disclosure', '"이 사이트는 무신사 큐레이터 등 제휴 마케팅 프로그램을 통해 ..."'::jsonb, '하단 제휴 대가성 문구', true),
--   ('public.banner', '{"level":"warning","text":"일부 상품은 전일 확인값입니다"}'::jsonb, '상단 갱신 배너', true),
--   ('ops.schedule', '{"primary_kst":"03:00","popular_kst":"20:30","report_kst":"08:00"}'::jsonb, '자동 갱신 시각', false),
--   ('ops.thresholds', '{"purchase_popular_viewers_min":1000,"ranking_price_max":50000}'::jsonb, '선정 임계값', false);
