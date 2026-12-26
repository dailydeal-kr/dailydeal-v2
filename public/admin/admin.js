/* 오늘의 득템 2단계 — 관리자 와이어프레임 (로컬 데모)
 * - 실제 로그인/저장 연결 전: ../data/catalog.json 을 읽어 화면만 구성하고, 편집은 메모리에만 유지
 * - Supabase Auth 연결 슬롯: signIn 은 admin/index.html 의 #auth-form (연결 후 supabase-js 로 교체)
 * - 하드코딩된 비밀번호·열쇠값 없음. 모든 비밀값은 배포 시 시크릿 저장소에만 둔다.
 */
(function () {
  'use strict';

  var CHANNELS = [
    { id: 'daangn', label: '당근 광고', source: 'daangn', medium: 'paid_social' },
    { id: 'youtube', label: '유튜브', source: 'youtube', medium: 'social' },
    { id: 'youtube_shorts', label: '유튜브 쇼츠', source: 'youtube_shorts', medium: 'social' },
    { id: 'naver_blog', label: '네이버 블로그', source: 'naver_blog', medium: 'social' },
    { id: 'naver_cafe', label: '네이버 카페', source: 'naver_cafe', medium: 'social' },
    { id: 'instagram', label: '인스타그램', source: 'instagram', medium: 'social' },
    { id: 'threads', label: '스레드', source: 'threads', medium: 'social' },
    { id: 'band', label: '밴드', source: 'band', medium: 'social' },
    { id: 'direct', label: '직접 접속', source: 'direct', medium: 'none' },
    { id: 'search_etc', label: '기타 검색 유입', source: 'search_etc', medium: 'organic' }
  ];
  var GROUPS = { ultra_deal: '초특가', purchase_popular: '구매 인기', ranking_under_50k: '5만원 이하 랭킹', conditional: '조건부 할인' };
  var DIFF_TYPES = [
    ['new', '최초 신규 등록'], ['kept', '기존 상품 유지'], ['price_down', '가격 인하'],
    ['price_up', '가격 인상'], ['sold_out_hidden', '품절 제외(즉시 숨김)'], ['ended_hidden', '판매 종료 제외'],
    ['criteria_removed', '선정 기준 미충족 제외'], ['restocked', '재입고 재등록'], ['price_unverified', '가격 미확인(기존 확인일 유지)'],
    ['stock_unverified', '재고 미확인(구매 가능 단정 안 함)']
  ];
  var STOCK_LABEL = {
    verified_available: '구매 가능', verified_limited: '구매 가능·한정', verified_sold_out: '품절',
    verified_largest_only: '최대 사이즈만', unverified_pending: '미확인(대기)', unverified_blocked: '미확인(차단)', unverified_error: '미확인(오류)'
  };

  var state = { catalog: null, items: [], blocked: [], campaigns: [], audit: [], settings: null, disclosure: '' };

  function esc(s) {
    if (s === null || s === undefined) { return ''; }
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function won(n) { return (n === null || n === undefined) ? '–' : Number(n).toLocaleString('ko-KR') + '원'; }
  function num(n) { return (n === null || n === undefined || isNaN(Number(n))) ? '–' : Number(n).toLocaleString('ko-KR'); }
  function nowKst() {
    try {
      return new Date().toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', hour12: false });
    } catch (e) { return new Date().toISOString(); }
  }
  function $(id) { return document.getElementById(id); }

  var toastTimer = null;
  function toast(msg) {
    var el = $('toast');
    if (!el) { return; }
    el.textContent = msg;
    el.classList.add('show');
    if (toastTimer) { window.clearTimeout(toastTimer); }
    toastTimer = window.setTimeout(function () { el.classList.remove('show'); }, 2400);
  }
  function addAudit(action, detail) {
    state.audit.unshift({ at: nowKst(), actor: 'demo-admin', action: action, detail: detail });
    if (state.audit.length > 100) { state.audit.length = 100; }
    renderHistory();
    renderBackupLog();
  }

  // ---------- dashboard ----------
  function renderDashboard() {
    var cat = state.catalog;
    var c = cat.meta.counts;
    var tiles = [
      { label: '게시 상품', value: c.published_total, sub: 'DB 저장 기준', cls: '' },
      { label: '초특가 상품', value: c.ultra_deal, sub: '오늘 ' + c.verified_stock_today + ' · 전일 ' + c.verified_stock_previous_day, cls: '' },
      { label: '구매 인기', value: c.purchase_popular, sub: '08:14 기준 충족 0개', cls: 'warn' },
      { label: '5만원 이하 랭킹', value: c.ranking_under_50k, sub: '재고 미확인', cls: 'warn' },
      { label: '조건부 할인', value: c.conditional, sub: '990원 이벤트', cls: '' },
      { label: '재고 미확인', value: c.unverified_stock, sub: '구매 가능 단정 안 함', cls: 'warn' }
    ];
    $('kpi-grid').innerHTML = tiles.map(function (t) {
      return '<div class="kpi ' + t.cls + '"><div class="kpi-label">' + esc(t.label) + '</div><div class="kpi-value">' + esc(t.value) +
        '</div><div class="kpi-sub">' + esc(t.sub) + '</div></div>';
    }).join('');

    var dotCls = cat.meta.run_status === 'complete' ? 'ok' : (cat.meta.run_status === 'failed' ? 'fail' : '');
    $('run-status-box').innerHTML =
      '<p class="status-line"><span class="dot ' + dotCls + '"></span>상태: <strong>' + esc(cat.meta.run_status_label) + '</strong></p>' +
      '<p class="status-line">마지막 성공 시각: ' + esc(cat.meta.last_success_at) + '</p>' +
      '<p class="status-line">옵션 재고 확인: ' + esc(cat.meta.last_stock_verified_at) + ' · 가격·랭킹 기준: ' + esc(cat.meta.last_price_verified_at) + '</p>' +
      '<p class="status-line">데이터 기준: ' + esc(cat.meta.data_as_of) + '</p>' +
      '<p class="hint">' + esc(cat.meta.run_status_reason) + '</p>';

    $('run-alert-box').innerHTML =
      '<p class="status-line">재고 미확인 상품: <strong>' + esc(c.unverified_stock) + '개</strong> (랭킹 20 · 조건부 2)</p>' +
      '<p class="status-line">후보에서 제외된 미확인: <strong>' + esc(c.excluded_unverified) + '개</strong></p>' +
      '<p class="status-line">전일 확인 후 당일 재확인 전: <strong>' + esc(c.verified_stock_previous_day) + '개</strong></p>' +
      '<p class="status-line">실패 원인 기록: <code>collection_runs.error_summary</code> — 아직 실제 수집 실행 기록 없음</p>';

    var rows = Object.keys(cat.groups).map(function (gid) {
      var g = cat.groups[gid];
      return '<tr><td>' + esc(GROUPS[gid] || gid) + '</td><td class="num">' + esc(g.count) + '</td><td>' + esc(g.item_ids.slice(0, 6).join(', ')) +
        (g.item_ids.length > 6 ? ' …' : '') + '</td><td>' + esc(g.badge_counts ? JSON.stringify(g.badge_counts) : (gid === 'ranking_under_50k' ? '재고 미확인' : '')) + '</td></tr>';
    }).join('');
    $('group-table').innerHTML = '<thead><tr><th>그룹</th><th>개수</th><th>상품 ID(앞부분)</th><th>메모</th></tr></thead><tbody>' + rows + '</tbody>';
  }

  // ---------- products ----------
  function filteredProducts() {
    var g = $('pf-group').value;
    var s = $('pf-status').value;
    var q = ($('pf-query').value || '').trim().toLowerCase();
    return state.items.filter(function (it) {
      var grp = it.groups && it.groups[0];
      if (g && grp !== g) { return false; }
      if (s && it.stock_check_status !== s) { return false; }
      if (q && ((it.brand || '') + ' ' + (it.name || '') + ' ' + (it.goods_no || '')).toLowerCase().indexOf(q) === -1) { return false; }
      return true;
    });
  }
  function renderProducts() {
    var list = filteredProducts();
    var head = '<thead><tr><th>#</th><th>그룹</th><th>ID</th><th>브랜드 / 상품명</th><th>판매가</th><th>할인</th><th>가격 상태</th><th>재고 상태</th><th>확인</th><th>노출</th><th>순서</th><th>작업</th></tr></thead>';
    var body = list.map(function (it) {
      var grp = it.groups && it.groups[0];
      var stockCls = String(it.stock_check_status).indexOf('unverified') === 0 ? 'unk' : (it.stock_check_status === 'verified_limited' ? 'warn' : 'ok');
      var priceCls = it.price_check_status === 'conditional_only' ? 'cond' : (it.price_check_status === 'verified' ? 'ok' : 'unk');
      return '<tr class="' + (it.is_visible ? '' : 'is-hidden') + '" data-row-id="' + esc(it.id) + '">' +
        '<td class="num">' + esc(it.sort_order) + '</td>' +
        '<td class="nowrap">' + esc(GROUPS[grp] || grp) + '</td>' +
        '<td class="nowrap">' + esc(it.goods_no) + '</td>' +
        '<td>' + esc(it.brand) + '<br><span class="hint">' + esc(it.name) + '</span></td>' +
        '<td class="num">' + won(it.sale_price) + '</td>' +
        '<td class="num">' + (it.discount_rate === null || it.discount_rate === undefined ? '–' : it.discount_rate + '%') + '</td>' +
        '<td><span class="tag ' + priceCls + '">' + esc(it.price_check_status) + '</span></td>' +
        '<td><span class="tag ' + stockCls + '">' + esc(it.stock_check_status) + '</span><br><span class="hint">' + esc(STOCK_LABEL[it.stock_check_status] || '') + '</span></td>' +
        '<td class="nowrap">' + esc(it.freshness === 'today' ? '오늘' : (it.freshness === 'previous_day' ? '전일' : '미확인')) + '</td>' +
        '<td>' + (it.is_visible ? '노출' : '숨김') + '</td>' +
        '<td class="nowrap"><button type="button" class="mini-btn" data-move="up" data-id="' + esc(it.id) + '">▲</button><button type="button" class="mini-btn" data-move="down" data-id="' + esc(it.id) + '">▼</button></td>' +
        '<td class="nowrap">' +
        '<button type="button" class="mini-btn" data-toggle-visible="' + esc(it.id) + '">' + (it.is_visible ? '숨김' : '승인·노출') + '</button>' +
        '<button type="button" class="mini-btn" data-edit-price="' + esc(it.id) + '">가격 수정</button>' +
        '<button type="button" class="mini-btn" data-remove="' + esc(it.id) + '">삭제</button>' +
        '</td></tr>';
    }).join('');
    $('product-table').innerHTML = head + '<tbody>' + (body || '<tr><td colspan="12">조건에 맞는 상품이 없습니다.</td></tr>') + '</tbody>';
    $('product-table-count').textContent = '표시 ' + list.length + '개 / 전체 ' + state.items.length + '개 (순서 변경·숨김·삭제는 이 화면 메모리에만 반영)';
  }
  function moveItem(id, dir) {
    var it = state.items.filter(function (x) { return x.id === id; })[0];
    if (!it) { return; }
    var grp = it.groups[0];
    var same = state.items.filter(function (x) { return x.groups[0] === grp; }).sort(function (a, b) { return a.sort_order - b.sort_order; });
    var idx = same.indexOf(it);
    var swap = same[dir === 'up' ? idx - 1 : idx + 1];
    if (!swap) { return; }
    var t = it.sort_order; it.sort_order = swap.sort_order; swap.sort_order = t;
    addAudit('product_reorder', grp + ' ' + it.goods_no + ' ↔ ' + swap.goods_no);
    renderProducts();
  }
  function handleProductAction(ev) {
    var t = ev.target;
    if (!t || !t.getAttribute) { return; }
    var id = t.getAttribute('data-toggle-visible');
    if (id) {
      var it = state.items.filter(function (x) { return x.id === id; })[0];
      if (it) { it.is_visible = !it.is_visible; addAudit('product_visibility', id + ' → ' + (it.is_visible ? '노출' : '숨김')); renderProducts(); }
      return;
    }
    var mv = t.getAttribute('data-move');
    if (mv) { moveItem(t.getAttribute('data-id'), mv); return; }
    var ep = t.getAttribute('data-edit-price');
    if (ep) {
      var item = state.items.filter(function (x) { return x.id === ep; })[0];
      if (item) {
        var v = window.prompt('새 판매가(원)를 입력하세요. 실제 확인한 가격만 입력하세요.', item.sale_price === null ? '' : String(item.sale_price));
        if (v !== null && v !== '') {
          var n = Number(v.replace(/[^0-9]/g, ''));
          if (!isNaN(n) && n > 0) {
            item.sale_price = n;
            item.price_check_status = 'verified';
            item.last_price_verified_at = new Date().toISOString();
            addAudit('product_price_edit', ep + ' → ' + n + '원');
            renderProducts();
          }
        }
      }
      return;
    }
    var rm = t.getAttribute('data-remove');
    if (rm) {
      state.items = state.items.filter(function (x) { return x.id !== rm; });
      addAudit('product_remove', rm);
      renderProducts();
    }
  }

  // ---------- review queue ----------
  function renderReview() {
    var un = state.items.filter(function (it) { return String(it.stock_check_status).indexOf('unverified') === 0; });
    var head = '<thead><tr><th>그룹</th><th>ID</th><th>브랜드 / 상품명</th><th>판매가</th><th>재고 상태</th><th>가격 확인</th><th>재고 확인</th><th>미확인 사유</th><th>작업</th></tr></thead>';
    var body = un.map(function (it) {
      return '<tr><td class="nowrap">' + esc(GROUPS[it.groups[0]]) + '</td><td class="nowrap">' + esc(it.goods_no) + '</td>' +
        '<td>' + esc(it.brand) + '<br><span class="hint">' + esc(it.name) + '</span></td>' +
        '<td class="num">' + won(it.sale_price) + '</td>' +
        '<td><span class="tag unk">' + esc(it.stock_check_status) + '</span></td>' +
        '<td class="nowrap">' + esc(it.last_price_verified_at || '–') + '</td>' +
        '<td class="nowrap">' + esc(it.last_stock_verified_at || '–') + '</td>' +
        '<td>' + esc(it.price_check_status === 'conditional_only' ? '조건부 990원 이벤트 — 옵션창 미열람' : '랭킹 응답에 옵션 재고 없음 — 옵션창 미열람') + '</td>' +
        '<td class="nowrap"><button type="button" class="mini-btn" data-flag="checked" data-id="' + esc(it.id) + '">수동 검증 반영(데모)</button><button type="button" class="mini-btn" data-flag="hide" data-id="' + esc(it.id) + '">숨김</button></td></tr>';
    }).join('');
    $('review-table').innerHTML = head + '<tbody>' + (body || '<tr><td colspan="9">검수 대기 상품이 없습니다.</td></tr>') + '</tbody>';

    var ex = state.catalog.selection_audit.excluded_unverified || [];
    $('excluded-table').innerHTML = '<thead><tr><th>ID</th><th>브랜드 / 상품명</th><th>판매가(참고)</th><th>제외 사유</th></tr></thead><tbody>' +
      (ex.map(function (e) {
        return '<tr><td>' + esc(e.goods_no) + '</td><td>' + esc(e.brand) + ' — ' + esc(e.name) + '</td><td class="num">' + won(e.sale_price) +
          '</td><td>' + esc(e.exclude_reason_text || e.exclude_reason) + '</td></tr>';
      }).join('') || '<tr><td colspan="4">없음</td></tr>') + '</tbody>';
  }
  function handleReviewAction(ev) {
    var t = ev.target;
    if (!t || !t.getAttribute) { return; }
    var flag = t.getAttribute('data-flag');
    if (!flag) { return; }
    var id = t.getAttribute('data-id');
    var it = state.items.filter(function (x) { return x.id === id; })[0];
    if (!it) { return; }
    if (flag === 'hide') {
      it.is_visible = false;
      it.exclude_reason = 'manual_review_hidden';
      addAudit('review_hide', id);
    } else {
      var memo = window.prompt('운영자 메모: 브라우저 옵션창에서 실제로 확인한 옵션/시각을 적어 주세요. (값을 임의로 구매 가능 처리하지 않습니다)');
      if (memo !== null) {
        it.review_memo = memo;
        addAudit('review_memo', id + ' — ' + memo);
      }
    }
    renderReview();
    renderProducts();
  }

  // ---------- changes ----------
  function renderChanges() {
    $('changes-table').innerHTML = '<thead><tr><th>실행 시각</th><th>상품 ID</th><th>변경 유형</th><th>이전</th><th>이후</th><th>메모</th></tr></thead>' +
      '<tbody><tr><td colspan="6">아직 수집 실행(run_item_diffs) 기록이 없습니다. 첫 자동 갱신(03:00 KST) 후 이 표가 채워집니다.</td></tr></tbody>';
    $('diff-type-list').innerHTML = DIFF_TYPES.map(function (d) {
      return '<li><code>' + esc(d[0]) + '</code> — ' + esc(d[1]) + '</li>';
    }).join('');
  }

  // ---------- excluded / blocked ----------
  function renderBlocked() {
    var rows = state.blocked.map(function (b, i) {
      return '<tr><td>' + esc(b.goods_no) + '</td><td>' + esc(b.reason) + '</td><td>' + esc(b.at) + '</td><td><button type="button" class="mini-btn" data-unblock="' + i + '">해제</button></td></tr>';
    }).join('');
    $('blocked-table').innerHTML = '<thead><tr><th>상품 ID</th><th>사유</th><th>등록 시각</th><th>작업</th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="4">등록된 금지 상품 ID가 없습니다.</td></tr>') + '</tbody>';

    var ex = state.items.filter(function (it) { return !it.is_visible || it.exclude_reason; });
    $('exclude-reason-table').innerHTML = '<thead><tr><th>ID</th><th>브랜드 / 상품명</th><th>제외 사유</th><th>그룹</th></tr></thead><tbody>' +
      (ex.map(function (it) {
        return '<tr><td>' + esc(it.goods_no) + '</td><td>' + esc(it.brand) + ' — ' + esc(it.name) + '</td><td>' + esc(it.exclude_reason || '관리자 숨김') + '</td><td>' + esc(GROUPS[it.groups[0]] || '') + '</td></tr>';
      }).join('') || '<tr><td colspan="4">제외된 상품이 없습니다.</td></tr>') + '</tbody>';
  }

  // ---------- affiliate ----------
  function renderAffiliate() {
    var head = '<thead><tr><th>ID</th><th>브랜드 / 상품명</th><th>일반 URL</th><th>제휴 URL</th><th>상태</th><th>수수료 메모</th></tr></thead>';
    var body = state.items.map(function (it) {
      return '<tr data-aff-id="' + esc(it.id) + '"><td class="nowrap">' + esc(it.goods_no) + '</td><td>' + esc(it.brand) + '<br><span class="hint">' + esc(it.name) + '</span></td>' +
        '<td><a href="' + esc(it.source_url) + '" target="_blank" rel="noopener noreferrer nofollow">' + esc(it.source_url) + '</a></td>' +
        '<td><input type="text" class="aff-url" data-id="' + esc(it.id) + '" value="' + esc(it.affiliate_url || '') + '" placeholder="승인 후 입력" style="width:220px"></td>' +
        '<td><select class="aff-status" data-id="' + esc(it.id) + '">' +
        ['none', 'pending', 'approved', 'rejected', 'ended'].map(function (s) {
          return '<option value="' + s + '"' + (it.affiliate_status === s ? ' selected' : '') + '>' + s + '</option>';
        }).join('') + '</select></td>' +
        '<td><input type="text" class="aff-memo" data-id="' + esc(it.id) + '" value="' + esc(it.affiliate_memo || '') + '" placeholder="예: 큐레이터 최대 10%·한도 확인" style="width:200px"></td></tr>';
    }).join('');
    $('affiliate-table').innerHTML = head + '<tbody>' + body + '</tbody>';
    $('affiliate-disclosure-input').value = state.disclosure;
  }
  function handleAffiliateChange(ev) {
    var t = ev.target;
    if (!t || !t.getAttribute) { return; }
    var id = t.getAttribute('data-id');
    if (!id) { return; }
    var it = state.items.filter(function (x) { return x.id === id; })[0];
    if (!it) { return; }
    if (t.classList.contains('aff-url')) { it.affiliate_url = t.value.trim() || null; addAudit('affiliate_url_update', id); }
    if (t.classList.contains('aff-status')) {
      it.affiliate_status = t.value;
      if (t.value !== 'approved') { it.is_affiliate_active = false; }
      addAudit('affiliate_status_update', id + ' → ' + t.value);
    }
    if (t.classList.contains('aff-memo')) { it.affiliate_memo = t.value.trim(); }
  }

  // ---------- ads / UTM ----------
  function fillChannelSelects() {
    var html = CHANNELS.map(function (c) { return '<option value="' + c.id + '">' + esc(c.label) + '</option>'; }).join('');
    $('utm-channel').innerHTML = html;
    $('camp-channel').innerHTML = html;
  }
  function buildUtmUrl() {
    var ch = CHANNELS.filter(function (c) { return c.id === $('utm-channel').value; })[0] || CHANNELS[0];
    var campaign = ($('utm-campaign').value || '').trim() || 'unnamed';
    var pid = ($('utm-product').value || '').trim();
    var base = 'https://dailydeal.kro.kr/';
    if (pid) { base = 'https://dailydeal.kro.kr/share/' + encodeURIComponent(pid); }
    var qs = 'utm_source=' + encodeURIComponent(ch.source) + '&utm_medium=' + encodeURIComponent(ch.medium) +
      '&utm_campaign=' + encodeURIComponent(campaign);
    return base + '?' + qs;
  }
  function renderCampaigns() {
    var head = '<thead><tr><th>채널</th><th>캠페인</th><th>일자</th><th>광고비</th><th>노출</th><th>클릭</th><th>CTR</th><th>CPC</th><th>방문</th><th>무신사 이동</th><th>제휴 수익</th><th>순수익</th></tr></thead>';
    var body = state.campaigns.map(function (c) {
      var ctr = c.impressions > 0 ? (c.clicks / c.impressions * 100).toFixed(2) + '%' : '–';
      var cpc = c.clicks > 0 ? Math.round(c.spend / c.clicks).toLocaleString('ko-KR') + '원' : '–';
      var net = (c.revenue === null || c.revenue === undefined) ? '–' : (c.revenue - c.spend).toLocaleString('ko-KR') + '원';
      var label = (CHANNELS.filter(function (x) { return x.id === c.channel; })[0] || { label: c.channel }).label;
      return '<tr><td>' + esc(label) + '</td><td>' + esc(c.name) + '</td><td class="nowrap">' + esc(c.date) + '</td><td class="num">' + num(c.spend) +
        '</td><td class="num">' + num(c.impressions) + '</td><td class="num">' + num(c.clicks) + '</td><td class="num">' + ctr + '</td><td class="num">' + cpc +
        '</td><td class="num">' + num(c.visits) + '</td><td class="num">' + num(c.out) + '</td><td class="num">' + (c.revenue === null || c.revenue === undefined ? '미확인' : num(c.revenue)) +
        '</td><td class="num">' + net + '</td></tr>';
    }).join('');
    $('campaign-table').innerHTML = head + '<tbody>' + (body || '<tr><td colspan="12">기록된 광고 캠페인이 없습니다. 실제 집행 후 확인된 숫자만 입력하세요.</td></tr>') + '</tbody>';
  }

  // ---------- stats ----------
  function renderStats() {
    var tiles = [
      { label: '오늘 방문자', value: '0', sub: '집계 전 · Worker 연결 후' },
      { label: '순 방문자', value: '0', sub: '익명 기기 토큰 기준' },
      { label: '페이지 조회', value: '0', sub: 'page_view 이벤트' },
      { label: '무신사 이동 클릭', value: '0', sub: 'outbound_click 이벤트' },
      { label: '찜하기', value: '0', sub: 'product_likes' },
      { label: '제휴 수익', value: '미확인', sub: '승인 전' }
    ];
    $('stats-kpi').innerHTML = tiles.map(function (t) {
      return '<div class="kpi"><div class="kpi-label">' + esc(t.label) + '</div><div class="kpi-value">' + esc(t.value) +
        '</div><div class="kpi-sub">' + esc(t.sub) + '</div></div>';
    }).join('');
    $('channel-table').innerHTML = '<thead><tr><th>유입 채널</th><th>방문</th><th>무신사 이동</th><th>비중</th></tr></thead><tbody>' +
      CHANNELS.map(function (c) { return '<tr><td>' + esc(c.label) + '</td><td class="num">0</td><td class="num">0</td><td class="num">–</td></tr>'; }).join('') + '</tbody>';
    $('top-table').innerHTML = '<thead><tr><th>순위</th><th>상품</th><th>조회</th><th>찜</th><th>이동 클릭</th></tr></thead><tbody><tr><td colspan="5">집계 전입니다.</td></tr></tbody>';
    $('daily-table').innerHTML = '<thead><tr><th>날짜</th><th>방문자</th><th>순 방문자</th><th>페이지 조회</th><th>체류시간</th><th>무신사 이동</th><th>모바일 비중</th></tr></thead><tbody><tr><td colspan="7">집계 전입니다.</td></tr></tbody>';
  }

  // ---------- settings ----------
  function loadSettingsToForm() {
    var s = state.settings;
    $('s-ultra-min').value = s.ultra_deal.target_min;
    $('s-ultra-max').value = s.ultra_deal.target_max;
    $('s-disc-priority').value = s.ultra_deal.discount_priority;
    $('s-price-priority').value = s.ultra_deal.price_priority_max;
    $('s-heart-min').value = s.ultra_deal.heart_priority_min;
    $('s-rating-min').value = s.ultra_deal.rating_priority_min;
    $('s-viewers-min').value = s.purchase_popular.viewers_min;
    $('s-popular-max').value = s.purchase_popular.target_max;
    $('s-rank-max').value = s.ranking_under_50k.price_max;
    $('s-rank-target').value = s.ranking_under_50k.target;
    $('s-primary-time').value = s.schedule.primary_kst;
    $('s-popular-time').value = s.schedule.popular_kst;
    $('s-report-time').value = s.schedule.report_kst;
    $('s-stale-days').value = s.freshness.stale_days;
    $('img-mode-text').textContent = s.image_display_mode;
  }
  function saveSettingsFromForm(ev) {
    if (ev) { ev.preventDefault(); }
    var s = state.settings;
    s.ultra_deal.target_min = Number($('s-ultra-min').value);
    s.ultra_deal.target_max = Number($('s-ultra-max').value);
    s.ultra_deal.discount_priority = Number($('s-disc-priority').value);
    s.ultra_deal.price_priority_max = Number($('s-price-priority').value);
    s.ultra_deal.heart_priority_min = Number($('s-heart-min').value);
    s.ultra_deal.rating_priority_min = Number($('s-rating-min').value);
    s.purchase_popular.viewers_min = Number($('s-viewers-min').value);
    s.purchase_popular.target_max = Number($('s-popular-max').value);
    s.ranking_under_50k.price_max = Number($('s-rank-max').value);
    s.ranking_under_50k.target = Number($('s-rank-target').value);
    s.schedule.primary_kst = $('s-primary-time').value;
    s.schedule.popular_kst = $('s-popular-time').value;
    s.schedule.report_kst = $('s-report-time').value;
    s.freshness.stale_days = Number($('s-stale-days').value);
    addAudit('settings_update', JSON.stringify({ schedule: s.schedule, viewers_min: s.purchase_popular.viewers_min }));
    toast('설정을 메모리에 저장했습니다. 배포 후에는 site_settings 테이블에 저장됩니다.');
  }

  // ---------- backup / export ----------
  function download(filename, content, mime) {
    var blob = new Blob([content], { type: mime || 'application/octet-stream' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  function csvEscape(v) {
    if (v === null || v === undefined) { return ''; }
    var s = String(v).replace(/"/g, '""');
    return /[",\n]/.test(s) ? '"' + s + '"' : s;
  }
  function exportJson() {
    download('dailydeal-catalog-backup-' + Date.now() + '.json', JSON.stringify(state.catalog, null, 2), 'application/json');
    addAudit('export_json', state.catalog.items.length + '개 상품');
    toast('JSON 내보내기를 시작했습니다.');
  }
  function exportCsv() {
    var cols = ['goods_no', 'brand', 'name', 'group', 'sale_price', 'normal_price', 'discount_rate', 'price_check_status', 'stock_check_status',
      'last_price_verified_at', 'last_stock_verified_at', 'is_visible', 'sort_order', 'source_url', 'image_license_status', 'affiliate_status'];
    var lines = [cols.join(',')];
    state.items.forEach(function (it) {
      lines.push([it.goods_no, it.brand, it.name, it.groups[0], it.sale_price, it.normal_price, it.discount_rate, it.price_check_status, it.stock_check_status,
        it.last_price_verified_at, it.last_stock_verified_at, it.is_visible, it.sort_order, it.source_url, it.image_license_status, it.affiliate_status].map(csvEscape).join(','));
    });
    download('dailydeal-products-' + Date.now() + '.csv', '\ufeff' + lines.join('\n'), 'text/csv;charset=utf-8');
    addAudit('export_csv', state.items.length + '개 상품');
    toast('CSV 내보내기를 시작했습니다.');
  }
  function exportSettings() {
    download('dailydeal-settings-' + Date.now() + '.json', JSON.stringify(state.settings, null, 2), 'application/json');
    addAudit('export_settings', 'settings');
    toast('설정 JSON 내보내기를 시작했습니다.');
  }
  function renderBackupLog() {
    var head = '<thead><tr><th>시각</th><th>작업</th><th>내용</th></tr></thead>';
    var rows = state.audit.slice(0, 20).map(function (a) {
      return '<tr><td class="nowrap">' + esc(a.at) + '</td><td>' + esc(a.action) + '</td><td>' + esc(a.detail) + '</td></tr>';
    }).join('');
    $('backup-log-table').innerHTML = head + '<tbody>' + (rows || '<tr><td colspan="3">내보내기 이력이 없습니다.</td></tr>') + '</tbody>';
  }
  function renderHistory() {
    var head = '<thead><tr><th>시각</th><th>작업자</th><th>작업</th><th>대상 / 내용</th></tr></thead>';
    var rows = state.audit.map(function (a) {
      return '<tr><td class="nowrap">' + esc(a.at) + '</td><td>' + esc(a.actor) + '</td><td>' + esc(a.action) + '</td><td>' + esc(a.detail) + '</td></tr>';
    }).join('');
    $('history-table').innerHTML = head + '<tbody>' + (rows || '<tr><td colspan="4">기록된 작업 이력이 없습니다.</td></tr>') + '</tbody>';
  }

  function switchTab(tab) {
    document.querySelectorAll('#admin-tabs .tab').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-tab') === tab);
    });
    document.querySelectorAll('.panel').forEach(function (p) {
      p.hidden = p.getAttribute('data-panel') !== tab;
    });
    if (tab === 'products') { renderProducts(); }
    if (tab === 'review') { renderReview(); }
    if (tab === 'excluded') { renderBlocked(); }
    if (tab === 'affiliate') { renderAffiliate(); }
    if (tab === 'settings') { loadSettingsToForm(); }
    if (tab === 'backup') { renderBackupLog(); }
    if (tab === 'history') { renderHistory(); }
    if (tab === 'dashboard') { renderDashboard(); }
  }

  function bind() {
    $('admin-tabs').addEventListener('click', function (ev) {
      var t = ev.target.closest ? ev.target.closest('.tab') : null;
      if (t) { switchTab(t.getAttribute('data-tab')); }
    });
    document.querySelectorAll('[data-goto]').forEach(function (b) {
      b.addEventListener('click', function () { switchTab(b.getAttribute('data-goto')); });
    });
    $('auth-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      toast('Supabase Auth 연결 후 관리자 계정으로 로그인할 수 있습니다.');
    });
    $('product-table').addEventListener('click', handleProductAction);
    $('review-table').addEventListener('click', handleReviewAction);
    $('blocked-table').addEventListener('click', function (ev) {
      var i = ev.target.getAttribute && ev.target.getAttribute('data-unblock');
      if (i !== null && i !== undefined) {
        var b = state.blocked.splice(Number(i), 1)[0];
        addAudit('blocked_remove', b ? b.goods_no : '');
        renderBlocked();
      }
    });
    ['pf-group', 'pf-status'].forEach(function (id) { $(id).addEventListener('change', renderProducts); });
    $('pf-query').addEventListener('input', renderProducts);

    $('btn-add-product').addEventListener('click', function () { $('add-product-form').hidden = false; });
    $('btn-add-cancel').addEventListener('click', function () { $('add-product-form').hidden = true; });
    $('add-product-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var ext = ($('ap-ext').value || '').trim();
      var src = $('ap-source').value;
      if (!ext) { toast('상품 ID는 필수입니다.'); return; }
      if (state.items.some(function (x) { return x.source_type === src && x.external_id === ext; })) { toast('이미 등록된 상품 ID입니다.'); return; }
      var checked = ($('ap-checked').value || '').trim();
      var stock = $('ap-stock').value;
      var newItem = {
        id: src + '-' + ext, source_type: src, external_id: ext, goods_no: ext, seller: src === 'musinsa' ? '무신사' : src,
        brand: ($('ap-brand').value || '').trim() || '미확인', name: ($('ap-name').value || '').trim() || '상품명 미확인',
        gender: $('ap-gender').value, category_group: $('ap-cat').value, category: null,
        normal_price: $('ap-normal').value ? Number($('ap-normal').value) : null,
        sale_price: $('ap-sale').value ? Number($('ap-sale').value) : null,
        discount_rate: null, conditional_price: null, conditional_discount_rate: null,
        source_url: src === 'musinsa' ? ('https://www.musinsa.com/products/' + ext) : null,
        affiliate_url: null, affiliate_status: 'none',
        image_url: null, image_license_status: 'unverified',
        musinsa_heart_display: null, musinsa_heart_count: null, self_like_count: 0,
        rating: null, review_count: null, ranking_rank: null, views_now: null, buyers_now: null, purchase_interest: null,
        variants: [], options_available: [], options_sold_out: [], option_summary_text: null,
        price_check_status: 'verified', stock_check_status: stock,
        last_price_verified_at: checked || null, last_stock_verified_at: stock.indexOf('verified') === 0 ? (checked || null) : null,
        freshness: 'unknown', is_new: true, groups: ['ultra_deal'], is_visible: false, exclude_reason: null,
        sort_order: 900 + state.items.length, data_source: 'manual_admin_entry', note: '관리자 직접 등록(승인 대기)'
      };
      state.items.push(newItem);
      addAudit('product_create', newItem.id + ' (승인 대기)');
      $('add-product-form').reset();
      $('add-product-form').hidden = true;
      renderProducts();
      toast('관리자 등록 상품을 추가했습니다(숨김·승인 대기 상태).');
    });

    $('blocked-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var gid = ($('block-id').value || '').trim();
      if (!gid) { toast('상품 ID를 입력하세요.'); return; }
      state.blocked.push({ goods_no: gid, reason: ($('block-reason').value || '').trim() || '운영자 지정', at: nowKst() });
      state.items.forEach(function (it) { if (it.external_id === gid) { it.is_visible = false; it.exclude_reason = 'blocked_product_id'; } });
      addAudit('blocked_add', gid);
      $('blocked-form').reset();
      renderBlocked();
      renderProducts();
    });

    $('affiliate-table').addEventListener('change', handleAffiliateChange);
    $('btn-save-disclosure').addEventListener('click', function () {
      state.disclosure = $('affiliate-disclosure-input').value;
      state.catalog.meta.affiliate_disclosure = state.disclosure;
      addAudit('affiliate_disclosure_update', '문구 갱신');
      toast('대가성 문구를 메모리에 저장했습니다(배포 후 site_settings에 저장).');
    });

    $('utm-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var url = buildUtmUrl();
      $('utm-result').textContent = url;
      addAudit('utm_link_generated', url);
    });
    $('campaign-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var clicks = Number($('camp-clicks').value || 0);
      var revRaw = $('camp-rev').value;
      state.campaigns.push({
        channel: $('camp-channel').value, name: ($('camp-name').value || '').trim() || '이름 없음', date: $('camp-date').value || '–',
        spend: Number($('camp-spend').value || 0), impressions: Number($('camp-impr').value || 0), clicks: clicks,
        visits: Number($('camp-visits').value || 0), out: Number($('camp-out').value || 0),
        revenue: revRaw === '' ? null : Number(revRaw)
      });
      addAudit('campaign_added', $('camp-channel').value + ' / ' + ($('camp-name').value || ''));
      $('campaign-form').reset();
      renderCampaigns();
      toast('캠페인을 추가했습니다(메모리).');
    });

    $('settings-form').addEventListener('submit', saveSettingsFromForm);
    $('btn-settings-reload').addEventListener('click', function () {
      loadSettingsToForm();
      toast('catalog.json 값으로 되돌렸습니다.');
    });

    $('btn-export-json').addEventListener('click', exportJson);
    $('btn-export-json-quick').addEventListener('click', exportJson);
    $('btn-export-csv').addEventListener('click', exportCsv);
    $('btn-export-settings').addEventListener('click', exportSettings);

    $('btn-run-now').addEventListener('click', function () {
      addAudit('collection_run_requested', '즉시 갱신 실행 요청 (데모 — 실제 실행 없음)');
      toast('데모: 즉시 갱신 요청을 운영 이력에 기록했습니다. 배포 후 GitHub Actions workflow_dispatch에 연결됩니다.');
    });
  }

  function init() {
    bind();
    fetch('../data/catalog.json', { cache: 'no-store' })
      .then(function (res) { if (!res.ok) { throw new Error('HTTP ' + res.status); } return res.json(); })
      .then(function (cat) {
        state.catalog = cat;
        state.items = cat.items.map(function (it) { return Object.assign({}, it); });
        state.settings = JSON.parse(JSON.stringify(cat.settings));
        state.disclosure = cat.meta.affiliate_disclosure;
        $('data-stamp').textContent = '기준 데이터: ' + cat.meta.data_as_of + ' · 생성 ' + cat.meta.generated_at;
        fillChannelSelects();
        renderDashboard();
        renderCampaigns();
        renderStats();
        renderChanges();
        renderHistory();
        renderBackupLog();
        addAudit('admin_open', '로컬 와이어프레임 열람');
      })
      .catch(function (err) {
        $('data-stamp').textContent = 'catalog.json을 불러오지 못했습니다: ' + err.message;
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
