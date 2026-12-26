/* 오늘의 득템 — 고객 화면 스크립트
 * data/catalog.json 을 읽어 상품 카드(사진 · 브랜드 · 상품명 · 할인율 · 할인가 · 정가 · 관심수)를 그립니다.
 * 카드 전체를 누르면 무신사 상품 페이지가 새 창에서 열립니다.
 */
(function () {
  'use strict';

  var DATA_URL = 'data/catalog.json';
  var TAB_KEYS = ['all', 'ultra_deal', 'ranking_under_50k', 'conditional'];

  var state = {
    catalog: null,
    items: [],
    byId: {},
    tab: 'all',
    query: '',
    sort: 'recommended'
  };

  // ---------- helpers ----------
  function esc(s) {
    if (s === null || s === undefined) { return ''; }
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function won(n) {
    if (n === null || n === undefined || isNaN(Number(n))) { return ''; }
    return Number(n).toLocaleString('ko-KR') + '원';
  }
  function numOr(v, fallback) {
    if (v === null || v === undefined || v === '' || isNaN(Number(v))) { return fallback; }
    return Number(v);
  }
  function isConditional(item) {
    if (item.price_check_status === 'conditional_only') { return true; }
    return Array.isArray(item.groups) && item.groups.indexOf('conditional') !== -1;
  }
  function effectivePrice(item) {
    if (isConditional(item)) { return numOr(item.conditional_price, numOr(item.sale_price, Infinity)); }
    return numOr(item.sale_price, Infinity);
  }
  function parseHeart(item) {
    if (item.musinsa_heart_count !== null && item.musinsa_heart_count !== undefined && !isNaN(Number(item.musinsa_heart_count))) {
      return Number(item.musinsa_heart_count);
    }
    var d = item.musinsa_heart_display;
    if (d === null || d === undefined || String(d).trim() === '') { return null; }
    var m = /([0-9]+(?:\.[0-9]+)?)\s*(천|만)?/.exec(String(d));
    if (!m) { return null; }
    var v = parseFloat(m[1]);
    if (m[2] === '천') { v *= 1000; }
    if (m[2] === '만') { v *= 10000; }
    return v;
  }
  function trimZero(s) { return String(s).replace(/\.0$/, ''); }
  function heartText(item) {
    var d = item.musinsa_heart_display;
    if (d !== null && d !== undefined && String(d).trim() !== '') { return String(d).trim(); }
    var c = item.musinsa_heart_count;
    if (c === null || c === undefined || isNaN(Number(c))) { return ''; }
    c = Number(c);
    if (c >= 10000) { return trimZero((c / 10000).toFixed(1)) + '만'; }
    if (c >= 1000) { return trimZero((c / 1000).toFixed(1)) + '천'; }
    return String(c);
  }
  function productUrl(item) {
    if (item.source_url) { return item.source_url; }
    if (item.goods_no) { return 'https://www.musinsa.com/products/' + encodeURIComponent(item.goods_no); }
    return 'https://www.musinsa.com/';
  }
  function placeholderSvg(brand) {
    var label = String(brand || '오늘의 득템').slice(0, 18);
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500" viewBox="0 0 400 500">' +
      '<rect width="400" height="500" fill="#eef0f3"/>' +
      '<text x="200" y="256" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="700" fill="#b3b7c0">' + esc(label) + '</text>' +
      '</svg>';
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }

  // ---------- card ----------
  function cardHtml(item) {
    var cond = isConditional(item);
    var brand = item.brand || '';
    var name = item.name || '';
    var alt = (brand + ' ' + name).trim() || '상품 이미지';
    var imgSrc = item.image_url ? item.image_url : placeholderSvg(brand);
    var media =
      '<div class="card-media">' +
      '<img src="' + esc(imgSrc) + '" alt="' + esc(alt) + '" loading="lazy" decoding="async" referrerpolicy="no-referrer"' +
      ' data-brand="' + esc(brand) + '"' + (item.image_url ? '' : ' data-ph="1"') + '>' +
      (cond ? '<span class="cond-badge">조건부</span>' : '') +
      '</div>';

    var priceHtml;
    if (cond) {
      priceHtml =
        '<div class="card-price">' +
        '<div class="price-row"><span class="price-label-cond">조건부</span><span class="price">' + esc(won(item.conditional_price)) + '</span></div>' +
        (item.sale_price !== null && item.sale_price !== undefined ? '<div class="price-note">일반가 ' + esc(won(item.sale_price)) + '</div>' : '') +
        '</div>';
    } else {
      var hasNormal = item.normal_price !== null && item.normal_price !== undefined && Number(item.normal_price) > Number(item.sale_price);
      priceHtml =
        '<div class="card-price">' +
        '<div class="price-row">' +
        (item.discount_rate !== null && item.discount_rate !== undefined ? '<span class="discount">' + esc(item.discount_rate) + '%</span>' : '') +
        '<span class="price">' + esc(won(item.sale_price)) + '</span>' +
        '</div>' +
        (hasNormal ? '<div class="price-was">' + esc(won(item.normal_price)) + '</div>' : '') +
        '</div>';
    }

    var ht = heartText(item);
    var heartHtml = ht ? '<span class="card-heart"><span class="heart-icon" aria-hidden="true">♥</span>' + esc(ht) + '</span>' : '';

    return '<a class="product-card" href="' + esc(productUrl(item)) + '" target="_blank" rel="noopener noreferrer" data-id="' + esc(item.id) + '">' +
      media +
      '<div class="card-body">' +
      '<span class="card-brand">' + esc(brand) + '</span>' +
      '<span class="card-name">' + esc(name) + '</span>' +
      priceHtml +
      heartHtml +
      '</div>' +
      '</a>';
  }

  // ---------- filter / sort ----------
  function itemsForTab(tab) {
    if (tab === 'all' || TAB_KEYS.indexOf(tab) === -1) { return state.items.slice(); }
    var g = state.catalog && state.catalog.groups ? state.catalog.groups[tab] : null;
    if (!g || !Array.isArray(g.item_ids)) { return []; }
    return g.item_ids.map(function (id) { return state.byId[id]; }).filter(Boolean);
  }

  function sortItems(list, mode) {
    var arr = list.slice();
    function byOrder(a, b) { return (numOr(a.sort_order, 99999) - numOr(b.sort_order, 99999)); }
    switch (mode) {
      case 'discount':
        arr.sort(function (a, b) {
          return numOr(b.discount_rate, -Infinity) - numOr(a.discount_rate, -Infinity) || byOrder(a, b);
        });
        break;
      case 'price':
        arr.sort(function (a, b) { return effectivePrice(a) - effectivePrice(b) || byOrder(a, b); });
        break;
      case 'heart':
        arr.sort(function (a, b) {
          return numOr(parseHeart(b), -Infinity) - numOr(parseHeart(a), -Infinity) || byOrder(a, b);
        });
        break;
      default:
        arr.sort(byOrder);
    }
    return arr;
  }

  function currentList() {
    var list = itemsForTab(state.tab);
    var q = state.query.trim().toLowerCase();
    if (q) {
      list = list.filter(function (item) {
        var hay = ((item.brand || '') + ' ' + (item.name || '') + ' ' + (item.category || '')).toLowerCase();
        return hay.indexOf(q) !== -1;
      });
    }
    return sortItems(list, state.sort);
  }

  // ---------- render ----------
  function render() {
    var grid = document.getElementById('grid');
    var empty = document.getElementById('empty');
    var countEl = document.getElementById('result-count');
    if (!grid) { return; }
    var list = currentList();
    grid.innerHTML = list.map(cardHtml).join('');
    if (empty) { empty.hidden = list.length !== 0; }
    if (countEl) {
      var q = state.query.trim();
      countEl.textContent = q
        ? '‘' + q + '’ 검색 결과 ' + list.length + '개'
        : list.length + '개 상품';
    }
  }

  function renderLoadError(message) {
    var grid = document.getElementById('grid');
    var empty = document.getElementById('empty');
    var countEl = document.getElementById('result-count');
    if (grid) { grid.innerHTML = ''; }
    if (countEl) { countEl.textContent = ''; }
    if (empty) {
      empty.hidden = false;
      var title = empty.querySelector('.empty-title');
      var desc = empty.querySelector('.empty-desc');
      if (title) { title.textContent = '상품을 불러오지 못했어요'; }
      if (desc) { desc.textContent = (message ? message + ' · ' : '') + '잠시 후 다시 시도해 주세요.'; }
    }
  }

  // ---------- events ----------
  function bindEvents() {
    var tabsEl = document.getElementById('filter-tabs');
    if (tabsEl) {
      tabsEl.addEventListener('click', function (ev) {
        var btn = ev.target && ev.target.closest ? ev.target.closest('button[data-tab]') : null;
        if (!btn) { return; }
        var tab = btn.getAttribute('data-tab');
        if (TAB_KEYS.indexOf(tab) === -1) { return; }
        state.tab = tab;
        Array.prototype.forEach.call(tabsEl.querySelectorAll('.filter-tab'), function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        render();
      });
    }

    var searchEl = document.getElementById('search');
    if (searchEl) {
      var timer = null;
      searchEl.addEventListener('input', function () {
        var v = searchEl.value || '';
        if (timer) { window.clearTimeout(timer); }
        timer = window.setTimeout(function () {
          state.query = v;
          render();
        }, 90);
      });
      searchEl.addEventListener('search', function () {
        state.query = searchEl.value || '';
        render();
      });
    }

    var sortEl = document.getElementById('sort');
    if (sortEl) {
      sortEl.addEventListener('change', function () {
        state.sort = sortEl.value || 'recommended';
        render();
      });
    }

    // 이미지 로드 실패 → 깔끔한 기본 이미지로 교체 (error 이벤트는 버블하지 않아 캡처 단계에서 받음)
    document.addEventListener('error', function (ev) {
      var img = ev.target;
      if (img && img.tagName === 'IMG' && img.getAttribute('data-brand') !== null && !img.getAttribute('data-ph')) {
        img.setAttribute('data-ph', '1');
        img.src = placeholderSvg(img.getAttribute('data-brand'));
      }
    }, true);
  }

  function init() {
    bindEvents();
    fetch(DATA_URL, { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) { throw new Error('HTTP ' + res.status); }
        return res.json();
      })
      .then(function (catalog) {
        state.catalog = catalog;
        state.items = Array.isArray(catalog.items) ? catalog.items : [];
        state.items.forEach(function (it) { state.byId[it.id] = it; });
        render();
      })
      .catch(function (err) {
        renderLoadError(err && err.message ? err.message : '');
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
