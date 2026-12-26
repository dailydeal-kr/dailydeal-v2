/**
 * 오늘의 득템(Daily Deal) — Cloudflare Worker API (2단계 설계 구현체, 배포하지 않음)
 *
 * 라우트
 *   GET  /api/health          상태 확인
 *   GET  /api/catalog         공개 상품 목록 (Supabase 뷰 v_public_catalog + v_public_settings)
 *   POST /api/like            비회원 찜 토글 (익명 기기 토큰 → SHA-256 해시 → RPC api_toggle_like)
 *   POST /api/click           방문·무신사 이동 클릭 이벤트 (RPC api_record_click, IP 원문 저장 없음)
 *   GET  /share/:id           카카오톡·SNS 공유용 동적 og:* HTML
 *
 * 환경 변수 (wrangler secret put / Pages > Settings > Variables and Secrets — 값은 저장소에 넣지 않음)
 *   SUPABASE_URL                  예: https://<project-ref>.supabase.co
 *   SUPABASE_ANON_KEY             Supabase anon(publishable) 키 — RLS 적용된 공개 키
 *   LIKE_HASH_SALT                기기 토큰 해시용 임의 문자열 (길게)
 *   SITE_URL                      예: https://dailydeal.kro.kr
 *   ALLOWED_ORIGIN                CORS 허용 출처 (쉼표 구분 가능)
 *   RATE_LIMIT_KV                 (선택) Workers KV 네임스페이스 바인딩 — 무료 KV 쓰기 한도(1,000/일) 주의.
 *                                 권장: Cloudflare 대시보드의 Rate limiting 규칙으로 /api/like·/api/click 보호.
 *   SUPABASE_SERVICE_ROLE_KEY     (선택) 관리자 서버 작업 전용. 공개 응답·브라우저에 절대 노출 금지. 이 파일의 공개 라우트는 사용하지 않음.
 *
 * 원칙
 *   - 가격·재고·순위를 이 Worker 가 만들어 내지 않는다. DB(검증된 값)만 읽는다.
 *   - IP 주소 원문을 저장하지 않는다. (레이트리밋 키 계산에만 임시 사용, 저장 안 함)
 *   - 서버 오류 시 절대 임의 데이터를 반환하지 않고 상태 코드와 오류를 반환한다.
 *   - 무신사 자동 크롤링/우회 코드는 없으며, 수집은 scripts/collect_adapters 의 수동 검증/공식 API 어댑터가 담당한다.
 */

const JSON_HEADERS = { 'content-type': 'application/json; charset=utf-8' };
const MAX_BODY_BYTES = 4096;
const DEFAULT_ALLOWED = 'https://dailydeal.kro.kr,https://dailydeal.pages.dev';

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get('Origin') || '';
    const cors = corsHeaders(origin, env);
    try {
      if (request.method === 'OPTIONS') {
        return new Response(null, { status: 204, headers: cors });
      }
      if (url.pathname === '/api/health' && request.method === 'GET') {
        return json({ ok: true, service: 'dailydeal-api', configured: isConfigured(env), time: new Date().toISOString() }, 200, cors);
      }
      if (url.pathname === '/api/catalog' && request.method === 'GET') {
        return await handleCatalog(url, env, ctx, cors);
      }
      if (url.pathname === '/api/like' && request.method === 'POST') {
        return await handleLike(request, env, cors);
      }
      if (url.pathname === '/api/click' && request.method === 'POST') {
        return await handleClick(request, env, cors);
      }
      if (url.pathname.startsWith('/share/') && request.method === 'GET') {
        return await handleShare(url, env, cors);
      }
      return json({ ok: false, error: 'not_found' }, 404, cors);
    } catch (err) {
      return json({ ok: false, error: 'internal_error', message: String(err && err.message ? err.message : err) }, 500, cors);
    }
  }
};

// ---------------------------------------------------------------------------
// 공통
// ---------------------------------------------------------------------------
function isConfigured(env) {
  return Boolean(env.SUPABASE_URL && env.SUPABASE_ANON_KEY);
}

function corsHeaders(origin, env) {
  const allowed = String(env.ALLOWED_ORIGIN || DEFAULT_ALLOWED).split(',').map(function (s) { return s.trim(); }).filter(Boolean);
  let allow = '';
  if (origin && (allowed.indexOf(origin) !== -1 || allowed.indexOf('*') !== -1)) { allow = origin; }
  const h = {
    'content-type': JSON_HEADERS['content-type'],
    'access-control-allow-methods': 'GET,POST,OPTIONS',
    'access-control-allow-headers': 'content-type,x-device-token',
    'access-control-max-age': '86400',
    'vary': 'Origin',
    'x-content-type-options': 'nosniff'
  };
  if (allow) { h['access-control-allow-origin'] = allow; }
  return h;
}

function json(body, status, headers) {
  return new Response(JSON.stringify(body), { status: status || 200, headers: Object.assign({}, JSON_HEADERS, headers || {}) });
}

function supabaseHeaders(env) {
  const anon = env.SUPABASE_ANON_KEY || '';
  return {
    apikey: anon,
    Authorization: 'Bearer ' + anon,
    'Content-Type': 'application/json',
    Accept: 'application/json'
  };
}

async function sbGet(env, pathAndQuery) {
  const res = await fetch(env.SUPABASE_URL.replace(/\/+$/, '') + '/rest/v1/' + pathAndQuery, {
    method: 'GET',
    headers: supabaseHeaders(env)
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error('supabase_get_' + res.status + ': ' + text.slice(0, 200));
  }
  return res.json();
}

async function sbRpc(env, fnName, payload) {
  const res = await fetch(env.SUPABASE_URL.replace(/\/+$/, '') + '/rest/v1/rpc/' + fnName, {
    method: 'POST',
    headers: supabaseHeaders(env),
    body: JSON.stringify(payload)
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
  return { ok: res.ok, status: res.status, data: data, text: text.slice(0, 300) };
}

async function readJsonBody(request) {
  const len = Number(request.headers.get('content-length') || 0);
  if (len > MAX_BODY_BYTES) { return { error: 'payload_too_large' }; }
  const text = await request.text();
  if (text.length > MAX_BODY_BYTES) { return { error: 'payload_too_large' }; }
  if (!text) { return { error: 'empty_body' }; }
  try {
    const v = JSON.parse(text);
    if (v === null || typeof v !== 'object' || Array.isArray(v)) { return { error: 'invalid_json' }; }
    return { body: v };
  } catch (e) {
    return { error: 'invalid_json' };
  }
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EVENT_TYPES = { page_view: 1, product_view: 1, outbound_click: 1, share_click: 1 };
const DEVICE_TYPES = { mobile: 1, pc: 1, tablet: 1 };

function cleanStr(v, max) {
  if (v === null || v === undefined) { return null; }
  const s = String(v).trim();
  if (!s) { return null; }
  return s.slice(0, max);
}

async function sha256Hex(text) {
  const data = new TextEncoder().encode(text);
  const buf = await crypto.subtle.digest('SHA-256', data);
  return Array.from(new Uint8Array(buf)).map(function (b) { return b.toString(16).padStart(2, '0'); }).join('');
}

/**
 * 간단한 버스트 제한.
 *  - 테스트/소규모 트래픽에서는 isolate 메모리 카운터로 같은 기기의 연속 요청을 막는다.
 *  - 전 지점 공통 보호는 Cloudflare 대시보드 Rate limiting 규칙(무료 범위 내) + Supabase 유니크 제약을 함께 쓴다.
 *  - RATE_LIMIT_KV 가 바인딩되어 있으면 60초 창 카운터를 KV 에 저장(무료 KV 쓰기 한도 주의).
 */
const memBuckets = new Map();
async function allowRequest(key, limit, env) {
  const nowMin = Math.floor(Date.now() / 60000);
  if (env && env.RATE_LIMIT_KV) {
    const kvKey = 'rl:' + key + ':' + nowMin;
    const cur = Number((await env.RATE_LIMIT_KV.get(kvKey)) || 0);
    if (cur >= limit) { return false; }
    await env.RATE_LIMIT_KV.put(kvKey, String(cur + 1), { expirationTtl: 120 });
    return true;
  }
  const cur = memBuckets.get(key) || { min: nowMin, n: 0 };
  if (cur.min !== nowMin) { cur.min = nowMin; cur.n = 0; }
  cur.n += 1;
  memBuckets.set(key, cur);
  if (memBuckets.size > 5000) { memBuckets.clear(); }
  return cur.n <= limit;
}

// ---------------------------------------------------------------------------
// GET /api/catalog
// ---------------------------------------------------------------------------
async function handleCatalog(url, env, ctx, cors) {
  if (!isConfigured(env)) {
    return json({ ok: false, error: 'not_configured', message: 'SUPABASE_URL / SUPABASE_ANON_KEY 환경 변수를 설정하세요.' }, 503, cors);
  }
  const cache = caches.default;
  const cacheKey = new Request(url.origin + '/api/catalog?v=1', { method: 'GET' });
  const cached = await cache.match(cacheKey);
  if (cached) {
    const hit = new Response(cached.body, cached);
    Object.keys(cors).forEach(function (k) { hit.headers.set(k, cors[k]); });
    return hit;
  }
  const wanted = new URL(url.href).searchParams.get('group');
  const groupFilter = wanted ? '&groups=cs.{' + encodeURIComponent(wanted) + '}' : '';
  const rows = await sbGet(env, 'v_public_catalog?select=*&order=sort_order.asc&limit=200' + groupFilter);
  const settings = await sbGet(env, 'v_public_settings?select=setting_key,value&limit=100');
  const payload = {
    ok: true,
    generated_at: new Date().toISOString(),
    source: 'supabase:v_public_catalog',
    settings: settings,
    items: rows
  };
  const res = json(payload, 200, cors);
  const cacheable = new Response(res.body, res);
  cacheable.headers.set('cache-control', 'public, max-age=60, s-maxage=60');
  if (ctx && ctx.waitUntil) { ctx.waitUntil(cache.put(cacheKey, cacheable.clone())); }
  return res;
}

// ---------------------------------------------------------------------------
// POST /api/like   body: { product_id: uuid, liked: boolean }   header: X-Device-Token
// ---------------------------------------------------------------------------
async function handleLike(request, env, cors) {
  if (!isConfigured(env)) {
    return json({ ok: false, error: 'not_configured' }, 503, cors);
  }
  const parsed = await readJsonBody(request);
  if (parsed.error === 'payload_too_large') { return json({ ok: false, error: parsed.error }, 413, cors); }
  if (parsed.error) { return json({ ok: false, error: parsed.error }, 400, cors); }
  const body = parsed.body;
  const productId = cleanStr(body.product_id, 64);
  const token = cleanStr(request.headers.get('X-Device-Token'), 200);
  const liked = body.liked === true;

  if (!productId || !UUID_RE.test(productId)) {
    return json({ ok: false, error: 'invalid_product_id' }, 400, cors);
  }
  if (!token || token.length < 16) {
    return json({ ok: false, error: 'missing_device_token' }, 400, cors);
  }
  const hash = await sha256Hex((env.LIKE_HASH_SALT || '') + '|' + token);
  if (await allowRequest('like:' + hash, 20, env) === false) {
    return json({ ok: false, error: 'rate_limited' }, 429, cors);
  }
  const rpc = await sbRpc(env, 'api_toggle_like', {
    p_product_id: productId,
    p_device_token_hash: hash,
    p_liked: liked
  });
  if (!rpc.ok) {
    return json({ ok: false, error: 'supabase_rpc_failed', status: rpc.status }, 502, cors);
  }
  const data = rpc.data && typeof rpc.data === 'object' ? rpc.data : { ok: false };
  return json(data, data.ok === false ? 400 : 200, cors);
}

// ---------------------------------------------------------------------------
// POST /api/click   body: { product_id?, event_type, utm_source?, utm_medium?, utm_campaign?, reference?, device_type?, landing_path? }
//            또는 query string 의 utm_* 를 읽는다. IP 원문은 저장하지 않는다.
// ---------------------------------------------------------------------------
async function handleClick(request, env, cors) {
  if (!isConfigured(env)) {
    return json({ ok: false, error: 'not_configured' }, 503, cors);
  }
  const parsed = await readJsonBody(request);
  if (parsed.error === 'payload_too_large') { return json({ ok: false, error: parsed.error }, 413, cors); }
  if (parsed.error) { return json({ ok: false, error: parsed.error }, 400, cors); }
  const body = parsed.body;
  const url = new URL(request.url);

  const eventType = EVENT_TYPES[body.event_type] ? body.event_type : 'outbound_click';
  const deviceType = DEVICE_TYPES[body.device_type] ? body.device_type : 'unknown';
  const productId = body.product_id && UUID_RE.test(String(body.product_id)) ? String(body.product_id) : null;

  // 기기 식별은 토큰 해시로만 (버스트 제한용, 저장하지 않음)
  const token = cleanStr(request.headers.get('X-Device-Token'), 200) || cleanStr(body.device_token, 200) || '';
  const bucketKey = 'click:' + (token ? await sha256Hex((env.LIKE_HASH_SALT || '') + '|' + token) : (request.headers.get('CF-Connecting-IP') || 'anonymous'));
  if (await allowRequest(bucketKey, 120, env) === false) {
    return json({ ok: false, error: 'rate_limited' }, 429, cors);
  }

  const rpc = await sbRpc(env, 'api_record_click', {
    p_product_id: productId,
    p_event_type: eventType,
    p_utm_source: cleanStr(body.utm_source || url.searchParams.get('utm_source'), 80),
    p_utm_medium: cleanStr(body.utm_medium || url.searchParams.get('utm_medium'), 80),
    p_utm_campaign: cleanStr(body.utm_campaign || url.searchParams.get('utm_campaign'), 80),
    p_device_type: deviceType,
    p_landing_path: cleanStr(body.landing_path || url.pathname, 200)
  });
  if (!rpc.ok) {
    return json({ ok: false, error: 'supabase_rpc_failed', status: rpc.status }, 502, cors);
  }
  return json(rpc.data && typeof rpc.data === 'object' ? rpc.data : { ok: true }, 200, cors);
}

// ---------------------------------------------------------------------------
// GET /share/:id — 카카오톡/SNS 공유용 og:* HTML
//   :id 는 external_id(무신사 goodsNo) 또는 products.id(uuid)
// ---------------------------------------------------------------------------
function escHtml(s) {
  return String(s === null || s === undefined ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function wonText(n) {
  if (n === null || n === undefined) { return '가격 확인 필요'; }
  return Number(n).toLocaleString('ko-KR') + '원';
}

async function handleShare(url, env, cors) {
  const id = decodeURIComponent(url.pathname.slice('/share/'.length).replace(/\/+$/, ''));
  const site = (env.SITE_URL || url.origin).replace(/\/+$/, '');
  if (!id || id.length > 64) {
    return new Response('<!doctype html><meta charset="utf-8"><p>잘못된 주소입니다.</p>', { status: 400, headers: { 'content-type': 'text/html; charset=utf-8' } });
  }
  if (!isConfigured(env)) {
    return new Response('<!doctype html><meta charset="utf-8"><p>공유 페이지가 아직 설정되지 않았습니다.</p>', { status: 503, headers: { 'content-type': 'text/html; charset=utf-8' } });
  }
  const isUuid = UUID_RE.test(id);
  const query = isUuid
    ? 'v_public_catalog?select=*&id=eq.' + encodeURIComponent(id) + '&limit=1'
    : 'v_public_catalog?select=*&external_id=eq.' + encodeURIComponent(id) + '&limit=1';
  let rows = [];
  try { rows = await sbGet(env, query); } catch (e) { rows = []; }
  const item = Array.isArray(rows) && rows[0] ? rows[0] : null;
  if (!item) {
    const notFound = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="robots" content="noindex">' +
      '<title>상품을 찾을 수 없습니다 — 오늘의 득템</title></head><body style="font-family:sans-serif;padding:32px">' +
      '<h1 style="font-size:20px">상품을 찾을 수 없습니다</h1><p>판매가 종료되었거나 게시되지 않은 상품입니다.</p>' +
      '<p><a href="' + escHtml(site + '/') + '">오늘의 득템 홈으로</a></p></body></html>';
    return new Response(notFound, { status: 404, headers: { 'content-type': 'text/html; charset=utf-8' } });
  }

  const price = item.price_check_status === 'conditional_only'
    ? '조건 충족 시 ' + wonText(item.conditional_price) + ' (일반 ' + wonText(item.sale_price) + ')'
    : (item.discount_rate ? item.discount_rate + '% ' : '') + wonText(item.sale_price);
  const title = (item.brand ? item.brand + ' ' : '') + item.name + ' — ' + price + ' | 오늘의 득템';
  const stockText = item.stock_check_status === 'verified_available' ? '구매 가능'
    : item.stock_check_status === 'verified_limited' ? '구매 가능(수량 한정)'
      : '재고 미확인';
  const desc = (item.brand || '') + ' ' + item.name + ' · ' + price + ' · ' + stockText +
    ' · 확인 ' + (item.last_stock_verified_at || item.last_price_verified_at || '미확인') + ' · 오늘의 득템';
  // 이미지 사용 승인이 확인된 상품만 og:image 로 노출한다.
  const canUseImage = item.image_url && item.image_license_status === 'approved';
  const imageTag = canUseImage ? '<meta property="og:image" content="' + escHtml(item.image_url) + '">' : '';
  const target = item.public_affiliate_url || item.source_url;
  const canonical = site + '/share/' + encodeURIComponent(item.external_id || item.id);
  const safeTitle = escHtml(title);
  const safeDesc = escHtml(desc.slice(0, 300));

  const html = '<!doctype html><html lang="ko"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>' + safeTitle + '</title>' +
    '<meta name="description" content="' + safeDesc + '">' +
    '<link rel="canonical" href="' + escHtml(canonical) + '">' +
    '<meta property="og:type" content="product">' +
    '<meta property="og:site_name" content="오늘의 득템">' +
    '<meta property="og:title" content="' + safeTitle + '">' +
    '<meta property="og:description" content="' + safeDesc + '">' +
    '<meta property="og:url" content="' + escHtml(canonical) + '">' +
    '<meta property="og:locale" content="ko_KR">' +
    imageTag +
    '<meta name="twitter:card" content="' + (canUseImage ? 'summary_large_image' : 'summary') + '">' +
    '<meta name="twitter:title" content="' + safeTitle + '">' +
    '<meta name="twitter:description" content="' + safeDesc + '">' +
    '</head><body style="font-family:-apple-system,\'Malgun Gothic\',sans-serif;max-width:560px;margin:0 auto;padding:24px;line-height:1.5">' +
    '<p style="font-size:13px;color:#666">오늘의 득템 · 매일 발견하는 브랜드 초특가</p>' +
    '<h1 style="font-size:20px;margin:8px 0">' + escHtml(item.brand || '') + ' ' + escHtml(item.name) + '</h1>' +
    '<p style="font-size:22px;font-weight:800;color:#e02020;margin:8px 0">' + escHtml(price) + '</p>' +
    '<p style="font-size:14px;color:#444">재고 상태: ' + escHtml(stockText) + ' · 가격 확인: ' + escHtml(item.last_price_verified_at || '미확인') +
    ' · 재고 확인: ' + escHtml(item.last_stock_verified_at || '미확인') + '</p>' +
    (target ? '<p><a style="display:inline-block;padding:12px 18px;background:#111827;color:#fff;border-radius:10px;text-decoration:none" href="' + escHtml(target) + '?utm_source=share&utm_medium=share_page&utm_campaign=share_' + encodeURIComponent(item.external_id || '') + '" rel="noopener noreferrer nofollow" target="_blank">무신사에서 보기</a></p>' : '') +
    '<p style="font-size:12px;color:#777;margin-top:16px">가격·재고는 확인 시각 기준이며 변동될 수 있습니다. 제휴 링크를 통해 구매 시 일정 수수료를 받을 수 있습니다.</p>' +
    '<p><a href="' + escHtml(site + '/') + '">오늘의 득템 전체 상품 보기</a></p>' +
    '</body></html>';

  return new Response(html, {
    status: 200,
    headers: Object.assign({
      'content-type': 'text/html; charset=utf-8',
      'cache-control': 'public, max-age=300',
      'x-content-type-options': 'nosniff'
    }, cors)
  });
}
