/* 오늘의 득템 2단계 프로토타입 — 공개 화면 스크립트
 * - data/catalog.json(실제 검증 데이터만)을 읽어 렌더링
 * - 찜은 localStorage에 유지, Worker API가 설정되면 /api/like·/api/click 어댑터로 전송
 * - window.DAILYDEAL_API_BASE = 'https://dailydeal-api.example.workers.dev' (비어 있으면 로컬 전용)
 */
(function () {
  'use strict';

  var API_BASE = String(window.DAILYDEAL_API_BASE || '').replace(/\/+$/, '');
  var LIKES_KEY = 'dailydeal_likes_v1';
  var TOKEN_KEY = 'dailydeal_device_token';
  var IMG_PREVIEW_KEY = 'dailydeal_img_preview';
  var UTM_KEY = 'dailydeal_utm_v1';

  var GROUP_KEYS = ['ultra_deal', 'purchase_popular', 'ranking_under_50k', 'conditional'];

  var state = {
    catalog: null,
    itemsById: {},
    likes: {},
    imagePreview: false,
    filters: { query: '', gender: '', category: '', price: '', discount: '', status: '', size: '', sort: 'recommended' }
  };

  // ---------- storage helpers ----------
  function readStore(key, fallback) {
    try {
      var raw = window.localStorage.getItem(key);
      return raw === null ? fallback : raw;
    } catch (e) { return fallback; }
  }
  function writeStore(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* private mode */ }
  }
  function loadLikes() {
    var out = {};
    var raw = readStore(LIKES_KEY, '[]');
    try {
      var arr = JSON.parse(raw);
      if (Array.isArray(arr)) { arr.forEach(function (id) { out[String(id)] = true; }); }
    } catch (e) { /* ignore broken value */ }
    return out;
  }
  function saveLikes() {
    writeStore(LIKES_KEY, JSON.stringify(Object.keys(state.likes)));
  }
  function getDeviceToken() {
    var t = readStore(TOKEN_KEY, '');
    if (!t) {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') {
        t = window.crypto.randomUUID();
      } else {
        t = 'dev-' + Math.random().toString(36).slice(2) + '-' + Date.now().toString(36);
      }
      writeStore(TOKEN_KEY, t);
    }
    return t;
  }
  function captureUtm() {
    var params = new URLSearchParams(window.location.search);
    var keys = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];
    var utm = {};
    var found = false;
    keys.forEach(function (k) {
      var v = params.get(k);
      if (v) { utm[k] = String(v).slice(0, 80); found = true; }
    });
    if (found) {
      utm.landing_path = window.location.pathname;
      writeStore(UTM_KEY, JSON.stringify(utm));
    }
    try { return JSON.parse(readStore(UTM_KEY, '{}')); } catch (e) { return {}; }
  }
  function detectDevice() {
    var w = window.innerWidth || 0;
    var ua = navigator.userAgent || '';
    if (/iPad|Tablet/i.test(ua) || (w >= 700 && w < 1024)) { return 'tablet'; }
    if (/Mobi|Android|iPhone/i.test(ua) || w < 700) { return 'mobile'; }
    return 'pc';
  }

  // ---------- format helpers ----------
  function esc(s) {
    if (s === null || s === undefined) { return ''; }
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtWon(n) {
    if (n === null || n === undefined) { return '미확인'; }
    return Number(n).toLocaleString('ko-KR') + '원';
  }
  function fmtCount(n, unit) {
    if (n === null || n === undefined) { return '미확인'; }
    return Number(n).toLocaleString('ko-KR') + (unit || '');
  }
  function isoToKstText(iso) {
    if (!iso) { return '미확인'; }
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(iso);
    if (!m) { return String(iso); }
    var date = m[1] + '-' + m[2] + '-' + m[3];
    if (!m[4]) { return date + ' (날짜만 확인)'; }
    return date + ' ' + m[4] + ':' + m[5] + ' KST';
  }
  function shortKst(iso) {
    if (!iso) { return '미확인'; }
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(iso);
    if (!m) { return String(iso); }
    if (!m[4]) { return m[2] + '-' + m[3] + ' 확인'; }
    return m[2] + '-' + m[3] + ' ' + m[4] + ':' + m[5] + ' 확인';
  }
  function parseHeart(display, count) {
    if (count !== null && count !== undefined) { return Number(count); }
    if (!display) { return null; }
    var m = /([0-9]+(?:\.[0-9]+)?)\s*(천|만)?/.exec(String(display));
    if (!m) { return null; }
    var v = parseFloat(m[1]);
    if (m[2] === '천') { v *= 1000; }
    if (m[2] === '만') { v *= 10000; }
    return v;
  }
  function placeholderSvg(item) {
    var brand = String(item.brand || '오늘의 득템').slice(0, 16);
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500" viewBox="0 0 400 500">' +
      '<rect width="400" height="500" fill="#e9ecf2"/>' +
      '<text x="200" y="232" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="700" fill="#6b7280">오늘의 득템</text>' +
      '<text x="200" y="266" text-anchor="middle" font-family="sans-serif" font-size="15" fill="#8b93a1">이미지 승인 전 대체 이미지</text>' +
      '<text x="200" y="298" text-anchor="middle" font-family="sans-serif" font-size="14" fill="#9aa1ae">' + esc(brand) + '</text>' +
      '</svg>';
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }

  // ---------- badges ----------
  function stockBadge(item) {
    switch (item.stock_check_status) {
      case 'verified_available': return { cls: 'badge-ok', text: '구매 가능' };
      case 'verified_limited': return { cls: 'badge-warn', text: '구매 가능 · 수량 한정' };
      case 'verified_sold_out': return { cls: 'badge-unk', text: '품절' };
      case 'verified_largest_only': return { cls: 'badge-unk', text: '최대 사이즈만 남음' };
      case 'unverified_blocked': return { cls: 'badge-unk', text: '재고 미확인 · 접근 차단' };
      case 'unverified_error': return { cls: 'badge-unk', text: '재고 미확인 · 확인 오류' };
      case 'unverified_pending': return { cls: 'badge-unk', text: '재고 미확인' };
      default: return { cls: 'badge-unk', text: '재고 미확인' };
    }
  }
  function isStockVerified(item) {
    return item.stock_check_status === 'verified_available' || item.stock_check_status === 'verified_limited';
  }
  function licenseBadgeText(item) {
    if (!item.image_url) { return '이미지 정보 미확인'; }
    switch (item.image_license_status) {
      case 'approved': return '이미지 승인됨';
      case 'owned': return '이미지 직접 보유';
      case 'permission_required': return '출처 무신사 CDN · 사용 승인 필요';
      default: return '이미지 승인 상태 미확인';
    }
  }
  function freshnessLine(item) {
    if (item.freshness === 'today') {
      return { cls: 'today', text: '오늘 확인 ' + shortKst(item.last_stock_verified_at || item.last_price_verified_at) };
    }
    if (item.freshness === 'previous_day') {
      return { cls: 'prev', text: '전일(12-25) 확인 · 당일 재확인 전' };
    }
    return { cls: '', text: '확인 시각 미확인' };
  }

  // ---------- card ----------
  function sizeChipsHtml(item) {
    var out = [];
    if (Array.isArray(item.variants) && item.variants.length) {
      item.variants.forEach(function (v) {
        var cls = 'size-chip';
        var label = v.option_label;
        if (v.status === 'sold_out') { cls += ' off'; }
        else if (v.remaining_count !== null && v.remaining_count !== undefined) {
          cls += ' low';
          label = v.option_label + ' (' + v.remaining_count + '개)';
        }
        var title = v.status === 'sold_out' ? '품절' : (v.delivery_note ? v.delivery_note : '구매 가능');
        if (v.restock_notice) { title += ' · 재입고 알림'; }
        out.push('<span class="' + cls + '" title="' + esc(title) + '">' + esc(label) + '</span>');
      });
      return '<div class="size-chips" aria-label="사이즈 옵션">' + out.join('') + '</div>';
    }
    if (Array.isArray(item.options_available) && item.options_available.length) {
      item.options_available.forEach(function (lbl) {
        out.push('<span class="size-chip">' + esc(lbl) + '</span>');
      });
      (item.options_sold_out || []).forEach(function (lbl) {
        out.push('<span class="size-chip off">' + esc(lbl) + '</span>');
      });
      return '<div class="size-chips" aria-label="구매 가능 옵션">' + out.join('') + '</div>';
    }
    return '';
  }

  function cardHtml(item) {
    var sb = stockBadge(item);
    var badges = [];
    var isConditional = item.price_check_status === 'conditional_only';
    if (item.is_new) { badges.push('<span class="badge badge-new">신규</span>'); }
    if (isConditional) { badges.push('<span class="badge badge-cond">조건부 할인</span>'); }
    else if (item.restock_review_required) { badges.push('<span class="badge badge-warn">재입고 확인 필요</span>'); }
    badges.push('<span class="badge ' + sb.cls + '">' + sb.text + '</span>');

    var media;
    var showImg = state.imagePreview && item.image_url;
    if (showImg) {
      media = '<img src="' + esc(item.image_url) + '" alt="' + esc((item.brand || '') + ' ' + (item.name || '')) +
        '" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-fallback="' + item.id + '">';
    } else {
      media = '<img class="ph" src="' + placeholderSvg(item) + '" alt="이미지 승인 전 대체 이미지">';
    }
    var mediaHtml =
      '<div class="card-media">' + media +
      '<div class="media-badges">' + badges.join('') + '</div>' +
      '<div class="media-foot"><span class="badge badge-lic">' + esc(licenseBadgeText(item)) + '</span></div>' +
      '</div>';

    var nameHtml;
    if (item.source_url) {
      nameHtml = '<a href="' + esc(item.source_url) + '" target="_blank" rel="noopener noreferrer nofollow" data-buy="' + esc(item.id) + '">' + esc(item.name || '상품명 미확인') + '</a>';
    } else {
      nameHtml = esc(item.name || '상품명 미확인');
    }

    // price block
    var priceHtml = '';
    if (isConditional) {
      priceHtml =
        '<div class="price-row">' +
        '<span class="price-normal">정상가 ' + fmtWon(item.normal_price) + '</span>' +
        '<span class="disc disc-cond">조건 충족 시 ' + (item.conditional_discount_rate !== null && item.conditional_discount_rate !== undefined ? item.conditional_discount_rate + '% ' : '') + fmtWon(item.conditional_price) + '</span>' +
        '<span class="price-sale">일반 ' + fmtWon(item.sale_price) + '</span>' +
        '</div>' +
        '<span class="price-sub">일반 판매가 기준 · 조건부 가격은 대상 고객(최근 1년 구매 이력 없음, 1천원 이상 함께 구매 등)에게만 적용</span>';
    } else {
      var hasNormal = item.normal_price !== null && item.normal_price !== undefined && item.normal_price > item.sale_price;
      priceHtml =
        '<div class="price-row">' +
        (item.normal_price !== null && item.normal_price !== undefined
          ? '<span class="price-normal">' + fmtWon(item.normal_price) + '</span>'
          : '<span class="price-sub">정상가 미확인</span>') +
        (item.discount_rate !== null && item.discount_rate !== undefined
          ? '<span class="disc">' + item.discount_rate + '%</span>' : '') +
        '<span class="price-sale">' + fmtWon(item.sale_price) + '</span>' +
        '</div>' +
        (hasNormal ? '' : '<span class="price-sub">정상가·할인율은 랭킹 응답에 없는 항목이라 미확인</span>');
    }

    // meta list (4절 항목)
    var meta = [];
    var heartTxt = item.musinsa_heart_display !== null && item.musinsa_heart_display !== undefined
      ? item.musinsa_heart_display
      : (item.musinsa_heart_count !== null && item.musinsa_heart_count !== undefined ? fmtCount(item.musinsa_heart_count) : '미확인');
    meta.push('<li><span class="k">하트(무신사)</span> ' + esc(heartTxt) + '</li>');
    meta.push('<li><span class="k">별점</span> ' + (item.rating !== null && item.rating !== undefined ? esc(item.rating) : '미확인') + '</li>');
    meta.push('<li><span class="k">상품평</span> ' + fmtCount(item.review_count, '개') + '</li>');
    if (item.ranking_rank !== null && item.ranking_rank !== undefined) {
      meta.push('<li><span class="k">무신사 랭킹</span> ' + item.ranking_rank + '위</li>');
    }
    if (item.views_now !== null && item.views_now !== undefined) {
      meta.push('<li><span class="k">보는 중</span> ' + fmtCount(item.views_now, '명') + '</li>');
    } else {
      meta.push('<li><span class="k">보는 중</span> 미공개</li>');
    }
    if (item.buyers_now !== null && item.buyers_now !== undefined) {
      meta.push('<li><span class="k">구매 중</span> ' + fmtCount(item.buyers_now, '명') + '</li>');
    } else {
      meta.push('<li><span class="k">구매 중</span> 미공개</li>');
    }
    if (item.purchase_interest !== null && item.purchase_interest !== undefined) {
      meta.push('<li title="구매 관심도 = 구매 중 ÷ 보는 중 × 100 (결제 전환율·판매량 아님)"><span class="k">구매 관심도</span> ' + esc(item.purchase_interest) + '%</li>');
    }
    if (item.public_sales_display) {
      meta.push('<li><span class="k">공개 판매량</span> ' + esc(item.public_sales_display) + '</li>');
    }

    // 사이즈 / 품절
    var availText;
    if (Array.isArray(item.options_available) && item.options_available.length) {
      availText = item.options_available.join(', ');
    } else if (isConditional) {
      availText = '미확인 (옵션창 미열람)';
    } else {
      availText = '미확인';
    }
    var soldText;
    if (isStockVerified(item)) {
      soldText = (item.options_sold_out && item.options_sold_out.length)
        ? '품절: ' + item.options_sold_out.join(', ')
        : '품절 옵션 없음';
    } else if (isConditional) {
      soldText = '미확인';
    } else {
      soldText = '미확인';
    }
    meta.push('<li class="meta-wide"><span class="k">구매 가능 사이즈</span> ' + esc(availText) + '</li>');
    meta.push('<li class="meta-wide"><span class="k">품절 여부</span> ' + esc(soldText) + '</li>');

    var fb = freshnessLine(item);
    var verifiedLine = '가격 확인 ' + esc(isoToKstText(item.last_price_verified_at)) +
      ' · 재고 확인 ' + esc(isoToKstText(item.last_stock_verified_at));
    var group = item.groups && item.groups.length ? item.groups[0] : '';
    var buyLabel = isConditional ? '조건 확인하기' : '구매하기';

    var likePressed = state.likes[item.id] ? 'true' : 'false';
    var likeCount = (Number(item.self_like_count) || 0) + (state.likes[item.id] ? 1 : 0);

    return '<article class="card" data-id="' + esc(item.id) + '" data-groups="' + esc(group) + '">' +
      mediaHtml +
      '<div class="card-body">' +
      '<div class="card-brand">' + esc(item.brand || '브랜드 미확인') + '</div>' +
      '<h3 class="card-name">' + nameHtml + '</h3>' +
      priceHtml +
      sizeChipsHtml(item) +
      '<ul class="meta-list">' + meta.join('') + '</ul>' +
      '<p class="verified-line ' + fb.cls + '">' + esc(fb.text) + '</p>' +
      '<p class="note-line">' + verifiedLine + '</p>' +
      (item.option_summary_text ? '<p class="note-line">옵션: ' + esc(item.option_summary_text) + '</p>' : '') +
      (item.note ? '<p class="note-line">' + esc(item.note) + '</p>' : '') +
      '<div class="card-actions">' +
      '<button type="button" class="btn like-btn" data-like="' + esc(item.id) + '" aria-pressed="' + likePressed + '">' +
      (state.likes[item.id] ? '♥ 찜함' : '♡ 찜하기') + '</button>' +
      '<a class="btn btn-buy" href="' + esc(item.source_url || '#') + '" target="_blank" rel="noopener noreferrer nofollow" data-buy="' + esc(item.id) + '">' + buyLabel + '</a>' +
      '</div>' +
      '<p class="note-line">자체 찜 ' + likeCount + '회 (프로토타입에서는 이 브라우저에만 저장)</p>' +
      '</div>' +
      '</article>';
  }

  // ---------- filtering / sorting ----------
  function availableSizeSet(item) {
    var set = {};
    if (Array.isArray(item.available_sizes) && item.available_sizes.length) {
      item.available_sizes.forEach(function (s) { set[String(s)] = true; });
    }
    if (Array.isArray(item.variants)) {
      item.variants.forEach(function (v) {
        if (v.status === 'available' && v.size) { set[String(v.size)] = true; }
      });
    }
    return set;
  }
  function matchesFilters(item) {
    var f = state.filters;
    if (f.query) {
      var q = f.query.trim().toLowerCase();
      var hay = ((item.brand || '') + ' ' + (item.name || '') + ' ' + (item.category || '')).toLowerCase();
      if (q && hay.indexOf(q) === -1) { return false; }
    }
    if (f.gender && item.gender !== f.gender) { return false; }
    if (f.category && item.category_group !== f.category) { return false; }
    if (f.price) {
      if (item.sale_price === null || item.sale_price === undefined) { return false; }
      if (Number(item.sale_price) > Number(f.price)) { return false; }
    }
    if (f.discount) {
      if (item.discount_rate === null || item.discount_rate === undefined) { return false; }
      if (Number(item.discount_rate) < Number(f.discount)) { return false; }
    }
    if (f.status === 'purchasable' && !isStockVerified(item)) { return false; }
    if (f.status === 'unverified' && String(item.stock_check_status).indexOf('unverified') !== 0) { return false; }
    if (f.status === 'new' && !item.is_new) { return false; }
    if (f.status === 'liked' && !state.likes[item.id]) { return false; }
    if (f.size) {
      var sizes = availableSizeSet(item);
      if (!sizes[f.size]) { return false; }
    }
    return true;
  }
  function sortItems(list, mode) {
    var arr = list.slice();
    function num(v) { return (v === null || v === undefined) ? -Infinity : Number(v); }
    function cmpText(a, b) { return String(a || '').localeCompare(String(b || ''), 'ko'); }
    switch (mode) {
      case 'price_asc':
        arr.sort(function (a, b) { return num(a.sale_price) - num(b.sale_price) || (a.sort_order || 0) - (b.sort_order || 0); });
        break;
      case 'discount_desc':
        arr.sort(function (a, b) {
          var da = num(a.discount_rate), db = num(b.discount_rate);
          if (da === db && a.price_check_status === 'conditional_only' && b.price_check_status !== 'conditional_only') { return -1; }
          if (da === db && b.price_check_status === 'conditional_only' && a.price_check_status !== 'conditional_only') { return 1; }
          return db - da || (a.sort_order || 0) - (b.sort_order || 0);
        });
        break;
      case 'heart_desc':
        arr.sort(function (a, b) {
          var ha = num(parseHeart(a.musinsa_heart_display, a.musinsa_heart_count));
          var hb = num(parseHeart(b.musinsa_heart_display, b.musinsa_heart_count));
          return hb - ha || (a.sort_order || 0) - (b.sort_order || 0);
        });
        break;
      case 'rating_desc':
        arr.sort(function (a, b) { return num(b.rating) - num(a.rating) || num(parseHeart(b.musinsa_heart_display, b.musinsa_heart_count)) - num(parseHeart(a.musinsa_heart_display, a.musinsa_heart_count)); });
        break;
      case 'review_desc':
        arr.sort(function (a, b) { return num(b.review_count) - num(a.review_count) || (a.sort_order || 0) - (b.sort_order || 0); });
        break;
      case 'new_desc':
        arr.sort(function (a, b) { return (b.is_new ? 1 : 0) - (a.is_new ? 1 : 0) || (a.sort_order || 0) - (b.sort_order || 0); });
        break;
      case 'interest_desc':
        arr.sort(function (a, b) { return num(b.purchase_interest) - num(a.purchase_interest) || (a.sort_order || 0) - (b.sort_order || 0); });
        break;
      case 'ranking_asc':
        arr.sort(function (a, b) {
          var ra = (a.ranking_rank === null || a.ranking_rank === undefined) ? 99999 : Number(a.ranking_rank);
          var rb = (b.ranking_rank === null || b.ranking_rank === undefined) ? 99999 : Number(b.ranking_rank);
          return ra - rb || (a.sort_order || 0) - (b.sort_order || 0);
        });
        break;
      default:
        arr.sort(function (a, b) { return (a.sort_order || 0) - (b.sort_order || 0) || cmpText(a.brand, b.brand); });
    }
    return arr;
  }

  // ---------- render ----------
  function setText(sel, text) {
    var el = document.querySelector(sel);
    if (el) { el.textContent = text; }
  }
  function renderStatusBar() {
    var bar = document.getElementById('status-bar');
    var meta = state.catalog.meta;
    var dotCls = meta.run_status === 'complete' ? 'ok' : (meta.run_status === 'failed' ? 'fail' : 'warn');
    var html = '';
    html += '<span><span class="status-dot ' + dotCls + '"></span>갱신 상태: <strong>' + esc(meta.run_status_label) + '</strong></span>';
    html += '<span class="status-chip">마지막 옵션 재고 확인 ' + esc(isoToKstText(meta.last_stock_verified_at)) + '</span>';
    html += '<span class="status-chip">가격·랭킹 기준 ' + esc(isoToKstText(meta.last_price_verified_at)) + '</span>';
    html += '<span class="status-chip">재고 미확인 ' + esc(meta.unverified_stock_count) + '개</span>';
    html += '<span class="status-chip">데이터 기준 ' + esc(isoToKstText(meta.data_as_of)) + '</span>';
    bar.innerHTML = html;
    bar.title = meta.run_status_reason;
    var aff = document.getElementById('affiliate-disclosure');
    if (aff) { aff.textContent = meta.affiliate_disclosure + ' (현재 제휴 링크 적용: ' + (meta.affiliate_active ? '예' : '아니오') + ')'; }
    var lic = document.getElementById('image-license-note');
    if (lic) { lic.textContent = meta.image_license_note; }
  }

  function renderGroupMeta() {
    var cat = state.catalog;
    GROUP_KEYS.forEach(function (key) {
      var g = cat.groups[key];
      var descEl = document.querySelector('[data-desc="' + key + '"]');
      if (descEl && g) { descEl.textContent = g.description || ''; }
      var metaEl = document.querySelector('[data-meta="' + key + '"]');
      if (metaEl && g) {
        var total = g.item_ids.length;
        var shown = document.querySelectorAll('#grid-' + key + ' .card').length;
        metaEl.textContent = '표시 ' + shown + '개 / 전체 ' + total + '개';
      }
    });
    var counts = cat.meta.counts;
    document.querySelectorAll('[data-count]').forEach(function (el) {
      var k = el.getAttribute('data-count');
      el.textContent = counts[k] !== undefined ? counts[k] : 0;
    });
  }

  function renderGroups() {
    var cat = state.catalog;
    var totalShown = 0;
    GROUP_KEYS.forEach(function (key) {
      var g = cat.groups[key];
      var grid = document.getElementById('grid-' + key);
      var empty = document.querySelector('[data-empty="' + key + '"]');
      var items = (g.item_ids || []).map(function (id) { return state.itemsById[id]; }).filter(Boolean);
      var filtered = items.filter(matchesFilters);
      var sorted = sortItems(filtered, state.filters.sort);
      totalShown += sorted.length;
      grid.innerHTML = sorted.map(cardHtml).join('');
      if (sorted.length === 0) {
        empty.hidden = false;
        if (items.length === 0) {
          empty.innerHTML = '<strong>' + esc(g.title) + ' — 현재 게시된 상품 0개</strong>' + esc(g.empty_message || '기준을 충족한 상품이 없습니다. 임의로 채우지 않았습니다.');
        } else {
          empty.innerHTML = '<strong>필터 조건에 맞는 상품이 없습니다</strong>필터를 바꾸거나 초기화해 보세요.';
        }
      } else {
        empty.hidden = true;
      }
    });
    var totalPublished = cat.meta.counts.published_total;
    var filterActive = Object.keys(state.filters).some(function (k) { return k !== 'sort' && state.filters[k]; });
    setText('#result-line', filterActive
      ? '필터 적용: ' + totalShown + '개 표시 (전체 ' + totalPublished + '개)'
      : '전체 ' + totalPublished + '개 상품 · 카드를 누르면 무신사 상품 페이지로 이동합니다.');
    renderGroupMeta();
  }

  function renderConditionalEvent() {
    var box = document.getElementById('conditional-event-terms');
    var ev = state.catalog.settings.conditional_event;
    if (!ev || !box) { return; }
    var terms = (ev.terms || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('');
    box.innerHTML = '<h3>' + esc(ev.name) + ' — 공식 조건 (' + esc(ev.period_start) + ' ~ ' + esc(ev.period_end) + ', 소진 시 조기 종료)</h3>' +
      '<ul>' + terms + '</ul>' +
      '<p>공식 이벤트 페이지: <a href="' + esc(ev.source_url) + '" target="_blank" rel="noopener noreferrer nofollow" data-buy="event-990">' + esc(ev.source_url) + '</a> · 조건 확인 ' + esc(isoToKstText(ev.checked_at)) + '</p>' +
      '<p>대상자 여부(최근 1년 구매 이력)는 로그인 계정으로 판정되어 비로그인으로는 확인할 수 없습니다: ' + esc(ev.unverifiable) + '</p>';
  }

  function renderExcluded() {
    var box = document.getElementById('excluded-box');
    var list = state.catalog.selection_audit.excluded_unverified || [];
    if (!box || !list.length) { return; }
    box.hidden = false;
    document.getElementById('excluded-list').innerHTML = list.map(function (e) {
      return '<li><strong>' + esc(e.brand) + '</strong> ' + esc(e.name) +
        ' <span class="ex-reason">— ' + esc(e.exclude_reason_text || e.exclude_reason) + '</span></li>';
    }).join('');
  }

  function summarizeFilters() {
    var f = state.filters;
    var parts = [];
    if (f.query) { parts.push('검색 "' + f.query + '"'); }
    if (f.gender) { parts.push({ men: '남성', women: '여성', unisex: '공용' }[f.gender]); }
    if (f.category) { parts.push({ clothing: '의류', shoes: '신발', bag: '가방', accessories: '잡화' }[f.category]); }
    if (f.price) { parts.push(Number(f.price).toLocaleString('ko-KR') + '원 이하'); }
    if (f.discount) { parts.push(f.discount + '% 이상'); }
    if (f.status) { parts.push({ purchasable: '구매 가능', unverified: '재고 미확인', new: '신규', liked: '찜함' }[f.status]); }
    if (f.size) { parts.push('사이즈 ' + f.size); }
    var sortEl = document.getElementById('f-sort');
    var sortLabel = sortEl && sortEl.options[sortEl.selectedIndex] ? sortEl.options[sortEl.selectedIndex].text : '';
    if (f.sort && f.sort !== 'recommended') { parts.push('정렬: ' + sortLabel); }
    return parts.length ? parts.join(' · ') : '전체 상품';
  }

  function renderAll() {
    renderGroups();
    renderConditionalEvent();
    renderExcluded();
    setText('#filter-summary', summarizeFilters());
  }

  // ---------- size filter options ----------
  function buildSizeOptions() {
    var sel = document.getElementById('f-size');
    if (!sel) { return; }
    var set = {};
    state.catalog.items.forEach(function (item) {
      var s = availableSizeSet(item);
      Object.keys(s).forEach(function (k) { set[k] = true; });
    });
    var sizes = Object.keys(set).sort(function (a, b) {
      var na = parseFloat(a), nb = parseFloat(b);
      if (!isNaN(na) && !isNaN(nb)) { return na - nb; }
      if (!isNaN(na)) { return -1; }
      if (!isNaN(nb)) { return 1; }
      return a.localeCompare(b);
    });
    sizes.forEach(function (s) {
      var opt = document.createElement('option');
      opt.value = s;
      opt.textContent = s;
      sel.appendChild(opt);
    });
  }

  // ---------- API adapters (Worker) ----------
  function apiLike(item, liked) {
    if (!API_BASE) { return; }
    fetch(API_BASE + '/api/like', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Device-Token': getDeviceToken() },
      body: JSON.stringify({ product_id: item.id, liked: liked })
    }).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok || !data || data.ok === false) {
          toast('찜 서버 동기화 실패 — 브라우저에만 저장했습니다.');
          return;
        }
        if (data.self_like_count !== undefined && state.catalog) {
          item.self_like_count = data.self_like_count;
          renderGroups();
        }
      });
    }).catch(function () { toast('찜 서버에 연결하지 못해 브라우저에만 저장했습니다.'); });
  }
  function apiClick(item, eventName) {
    if (!API_BASE) { return; }
    var utm = captureUtm();
    var payload = {
      product_id: item && item.id ? item.id : null,
      event_type: eventName || 'outbound_click',
      utm_source: utm.utm_source || null,
      utm_medium: utm.utm_medium || null,
      utm_campaign: utm.utm_campaign || null,
      reference: utm.utm_content || null,
      device_type: detectDevice()
    };
    try {
      fetch(API_BASE + '/api/click', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        keepalive: true
      }).catch(function () { /* 통계 실패는 사용자 이동을 막지 않음 */ });
    } catch (e) { /* ignore */ }
  }

  var toastTimer = null;
  function toast(msg) {
    var el = document.getElementById('toast');
    if (!el) { return; }
    el.textContent = msg;
    el.classList.add('show');
    if (toastTimer) { window.clearTimeout(toastTimer); }
    toastTimer = window.setTimeout(function () { el.classList.remove('show'); }, 2200);
  }

  // ---------- events ----------
  function bindEvents() {
    var toggle = document.getElementById('filter-toggle');
    var body = document.getElementById('filter-body');
    toggle.addEventListener('click', function () {
      var open = toggle.getAttribute('aria-expanded') === 'true';
      toggle.setAttribute('aria-expanded', open ? 'false' : 'true');
      body.hidden = open;
    });

    function bindFilter(id, key, isCheckbox) {
      var el = document.getElementById(id);
      if (!el) { return; }
      el.addEventListener('change', function () {
        state.filters[key] = isCheckbox ? (el.checked ? '1' : '') : el.value;
        renderGroups();
        setText('#filter-summary', summarizeFilters());
      });
      if (el.type === 'search' || el.type === 'text') {
        el.addEventListener('input', function () {
          state.filters[key] = el.value;
          renderGroups();
          setText('#filter-summary', summarizeFilters());
        });
      }
    }
    bindFilter('f-query', 'query');
    bindFilter('f-gender', 'gender');
    bindFilter('f-category', 'category');
    bindFilter('f-price', 'price');
    bindFilter('f-discount', 'discount');
    bindFilter('f-status', 'status');
    bindFilter('f-size', 'size');
    bindFilter('f-sort', 'sort');

    document.getElementById('filter-reset').addEventListener('click', function () {
      ['f-query', 'f-gender', 'f-category', 'f-price', 'f-discount', 'f-status', 'f-size'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) { el.value = ''; }
      });
      var sortEl = document.getElementById('f-sort');
      if (sortEl) { sortEl.value = 'recommended'; }
      state.filters = { query: '', gender: '', category: '', price: '', discount: '', status: '', size: '', sort: 'recommended' };
      renderGroups();
      setText('#filter-summary', summarizeFilters());
    });

    var imgToggle = document.getElementById('image-preview-toggle');
    if (imgToggle) {
      imgToggle.checked = state.imagePreview;
      imgToggle.addEventListener('change', function () {
        state.imagePreview = imgToggle.checked;
        writeStore(IMG_PREVIEW_KEY, state.imagePreview ? '1' : '0');
        renderGroups();
        if (state.imagePreview) { toast('로컬 확인용으로 무신사 CDN 이미지를 불러옵니다. 승인 전 게시 금지.'); }
      });
    }

    // 이미지 로드 실패 → 안전한 대체 SVG로 교체 (error 이벤트는 버블하지 않아 캡처 단계에서 받음)
    document.addEventListener('error', function (ev) {
      var img = ev.target;
      if (img && img.tagName === 'IMG' && img.getAttribute('data-fallback')) {
        var fitem = state.itemsById[img.getAttribute('data-fallback')];
        if (fitem) {
          img.className = 'ph';
          img.src = placeholderSvg(fitem);
          img.removeAttribute('data-fallback');
        }
      }
    }, true);

    document.addEventListener('click', function (ev) {
      var likeBtn = ev.target.closest ? ev.target.closest('[data-like]') : null;
      if (likeBtn) {
        var id = likeBtn.getAttribute('data-like');
        var item = state.itemsById[id];
        if (!item) { return; }
        var wasLiked = !!state.likes[id];
        if (wasLiked) { delete state.likes[id]; } else { state.likes[id] = true; }
        saveLikes();
        renderGroups();
        toast(wasLiked ? '찜을 해제했습니다.' : '찜했습니다. (이 브라우저에 저장)');
        apiLike(item, !wasLiked);
        return;
      }
      var buyLink = ev.target.closest ? ev.target.closest('[data-buy]') : null;
      if (buyLink) {
        var bid = buyLink.getAttribute('data-buy');
        apiClick(state.itemsById[bid] || null, 'outbound_click');
        return;
      }
      var openBtn = ev.target.closest ? ev.target.closest('[data-open-dialog]') : null;
      if (openBtn) {
        var dlg = document.getElementById(openBtn.getAttribute('data-open-dialog'));
        if (dlg && typeof dlg.showModal === 'function') { dlg.showModal(); }
        return;
      }
    });
  }

  function init() {
    state.likes = loadLikes();
    state.imagePreview = readStore(IMG_PREVIEW_KEY, '0') === '1';
    captureUtm();
    bindEvents();

    fetch('data/catalog.json', { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) { throw new Error('HTTP ' + res.status); }
        return res.json();
      })
      .then(function (catalog) {
        state.catalog = catalog;
        catalog.items.forEach(function (it) { state.itemsById[it.id] = it; });
        buildSizeOptions();
        renderStatusBar();
        renderAll();
        apiClick(null, 'page_view');
      })
      .catch(function (err) {
        var bar = document.getElementById('status-bar');
        if (bar) {
          bar.innerHTML = '<span><span class="status-dot fail"></span>상품 데이터를 불러오지 못했습니다 (' + esc(err.message) + ')</span>';
        }
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
