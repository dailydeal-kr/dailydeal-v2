/* 오늘의 득템 2단계 — DOM 스모크 테스트(jsdom)
 * 공개 화면(index.html+app.js)과 관리자(index.html+admin.js)를 jsdom으로 실행해
 * 카드 수·배지·필터·정렬·찜(localStorage)·이미지 미리보기·UTM·캠페인 계산·운영 이력을 확인한다.
 * 실행: jsdom 이 설치된 폴더에서 `node <이 파일>` (NODE_PATH 또는 node_modules 위치)
 */
import { JSDOM, VirtualConsole } from 'jsdom';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
// 사용: jsdom 설치 폴더에서 NODE_PATH=... node scripts/smoke_test_dom.mjs
// (2단계 검증 시 임시 폴더에 jsdom@24 설치 후 실행 — 프로젝트 의존성 아님)
const here = path.dirname(fileURLToPath(import.meta.url));
const pub = path.resolve(here, '../public');
const catalogText = fs.readFileSync(path.join(pub, 'data/catalog.json'), 'utf8');
const catalog = JSON.parse(catalogText);
let errors = [];
function makeDom(htmlPath, baseUrl, scriptPath, fetchRel) {
  let html = fs.readFileSync(htmlPath, 'utf8');
  html = html.replace(/<script src="[^"]+" defer><\/script>/g, '');
  const vc = new VirtualConsole();
  vc.on('jsdomError', (e) => errors.push('jsdomError: ' + e.message));
  vc.on('error', (...a) => errors.push('console.error: ' + a.join(' ')));
  const dom = new JSDOM(html, { url: baseUrl, runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: vc });
  const { window } = dom;
  window.addEventListener('error', (e) => errors.push('window error: ' + (e.error && e.error.stack || e.message)));
  window.fetch = async (url) => {
    if (String(url).indexOf(fetchRel.replace('data/catalog.json', '')) === -1 && String(url) !== fetchRel) throw new Error('unexpected fetch ' + url);
    return { ok: true, status: 200, json: async () => JSON.parse(catalogText) };
  };
  if (!window.crypto || !window.crypto.randomUUID) {
    try { Object.defineProperty(window, 'crypto', { value: { randomUUID: () => '12345678-1234-4123-8123-123456789012', getRandomValues: (a) => a } }); } catch (e) {}
  }
  window.eval(fs.readFileSync(scriptPath, 'utf8'));
  return dom;
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
const ok = (name, cond, detail) => { results.push([name, !!cond, detail || '']); console.log((cond ? 'PASS ' : 'FAIL ') + name + (detail ? ' — ' + detail : '')); };

// ---------- public page ----------
{
  const dom = makeDom(path.join(pub, 'index.html'), 'https://dailydeal.kro.kr/', path.join(pub, 'app.js'), 'data/catalog.json');
  const { window } = dom; const doc = window.document;
  await wait(300);
  const q = (s) => doc.querySelectorAll(s);
  ok('public: 초특가 카드 30', q('#grid-ultra_deal .card').length === 30, String(q('#grid-ultra_deal .card').length));
  ok('public: 구매 인기 카드 0 + 빈 상태 안내', q('#grid-purchase_popular .card').length === 0 && !doc.querySelector('[data-empty="purchase_popular"]').hidden && doc.querySelector('[data-empty="purchase_popular"]').textContent.indexOf('08:14') !== -1);
  ok('public: 랭킹 카드 20', q('#grid-ranking_under_50k .card').length === 20, String(q('#grid-ranking_under_50k .card').length));
  ok('public: 조건부 카드 2', q('#grid-conditional .card').length === 2);
  ok('public: 전체 카드 52', q('.card').length === 52, String(q('.card').length));
  ok('public: 상태 배너(부분 갱신·재고 미확인 22개)', doc.getElementById('status-bar').textContent.indexOf('부분 갱신(partial)') !== -1 && doc.getElementById('status-bar').textContent.indexOf('재고 미확인 22개') !== -1);
  ok('public: 미확인 배지 개수(카드 안 badge-unk) >= 22', q('.badge-unk').length >= 22, String(q('.badge-unk').length));
  ok('public: 가격 미표시 → 미확인 처리(랭킹 카드 정상가 미확인 문구)', doc.body.textContent.indexOf('정상가 미확인') !== -1);
  ok('public: 하트·별점 미확인 표시 존재', doc.body.textContent.indexOf('미확인') !== -1);
  ok('public: 조건부 그룹 이벤트 조건 박스', doc.getElementById('conditional-event-terms').textContent.indexOf('12.03') !== -1 && doc.getElementById('conditional-event-terms').textContent.indexOf('12.31') !== -1);
  ok('public: 제외 후보 3건 목록', q('#excluded-list li').length === 3, String(q('#excluded-list li').length));
  ok('public: 대체 이미지 SVG 사용(승인 전)', q('.card-media img.ph').length === 52 && q('.card-media img[src^="https://image.msscdn.net"]').length === 0);
  ok('public: 이미지 라이선스 배지(승인 필요/미확인)', doc.body.textContent.indexOf('사용 승인 필요') !== -1 && doc.body.textContent.indexOf('이미지 정보 미확인') !== -1);

  // filter: gender women
  const sel = (id, v) => { const el = doc.getElementById(id); el.value = v; el.dispatchEvent(new window.Event('change', { bubbles: true })); };
  sel('f-gender', 'women');
  ok('public: 필터 성별=여성 → 3개', q('.card').length === 3, String(q('.card').length));
  sel('f-gender', '');
  sel('f-status', 'purchasable');
  ok('public: 필터 구매 가능 → 30개', q('.card').length === 30, String(q('.card').length));
  sel('f-status', 'unverified');
  ok('public: 필터 재고 미확인 → 22개', q('.card').length === 22, String(q('.card').length));
  sel('f-status', '');
  sel('f-price', '15000');
  ok('public: 필터 15,000원 이하 → 개수 계산 검증', q('.card').length === catalog.items.filter(i => i.sale_price !== null && i.sale_price <= 15000).length, String(q('.card').length));
  sel('f-price', '');
  sel('f-sort', 'discount_desc');
  const first = doc.querySelector('.card');
  ok('public: 정렬 할인율순 첫 카드 = 1451636(92%)', first && first.getAttribute('data-id') === 'musinsa-1451636', first && first.getAttribute('data-id'));
  sel('f-sort', 'price_asc');
  ok('public: 정렬 낮은 가격순 첫 카드 = 1451636(8,320원)', doc.querySelector('.card').getAttribute('data-id') === 'musinsa-1451636');
  sel('f-sort', 'ranking_asc');
  ok('public: 정렬 랭킹순 첫 카드 랭킹 3위 5568780', doc.querySelector('.card').getAttribute('data-id') === 'musinsa-5568780' || doc.querySelector('#grid-ultra_deal .card').getAttribute('data-id') === 'musinsa-5568780');
  sel('f-sort', 'recommended');
  // like toggle
  const likeBtn = doc.querySelector('[data-like="musinsa-2670700"]');
  likeBtn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const liked = JSON.parse(window.localStorage.getItem('dailydeal_likes_v1') || '[]');
  ok('public: 찜 클릭 → localStorage 저장 & aria-pressed', liked.indexOf('musinsa-2670700') !== -1 && doc.querySelector('[data-like="musinsa-2670700"]').getAttribute('aria-pressed') === 'true', JSON.stringify(liked));
  sel('f-status', 'liked');
  ok('public: 필터 찜한 상품 → 1개', q('.card').length === 1, String(q('.card').length));
  sel('f-status', '');
  // image preview toggle
  const cb = doc.getElementById('image-preview-toggle'); cb.checked = true; cb.dispatchEvent(new window.Event('change', { bubbles: true }));
  const imgs = q('.card-media img[src^="https://image.msscdn.net"]').length;
  const expected = catalog.items.filter(i => i.image_url).length;
  ok('public: 이미지 미리보기 켜면 image_url 상품만 실제 URL 참조', imgs === expected && q('.card-media img.ph').length === 52 - expected, imgs + '/' + expected);
  ok('public: 렌더 중 JS 오류 0', errors.length === 0, errors.slice(0, 3).join(' | '));
}
// ---------- admin page ----------
{
  errors = [];
  const dom = makeDom(path.join(pub, 'admin/index.html'), 'https://dailydeal.kro.kr/admin/', path.join(pub, 'admin/admin.js'), '../data/catalog.json');
  const { window } = dom; const doc = window.document;
  await wait(300);
  const q = (s) => doc.querySelectorAll(s);
  ok('admin: 대시보드 KPI 6개', q('#kpi-grid .kpi').length === 6, String(q('#kpi-grid .kpi').length));
  const clickTab = (t) => doc.querySelector('.tab[data-tab="' + t + '"]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  clickTab('products');
  ok('admin: 상품 관리 표 52행', q('#product-table tbody tr').length === 52, String(q('#product-table tbody tr').length));
  clickTab('review');
  ok('admin: 미확인 검수 큐 22행 + 제외 후보 3행', q('#review-table tbody tr').length === 22 && q('#excluded-table tbody tr').length === 3, q('#review-table tbody tr').length + '/' + q('#excluded-table tbody tr').length);
  clickTab('affiliate');
  ok('admin: 제휴 링크 표 52행 + 상태 select', q('#affiliate-table tbody tr').length === 52 && q('#affiliate-table select').length === 52);
  clickTab('ads');
  const ch = doc.getElementById('utm-channel'); ch.value = 'daangn';
  doc.getElementById('utm-campaign').value = '1226_겨울패딩';
  doc.getElementById('utm-product').value = '2670700';
  doc.getElementById('utm-form').dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }));
  ok('admin: UTM 링크 생성', doc.getElementById('utm-result').textContent === 'https://dailydeal.kro.kr/share/2670700?utm_source=daangn&utm_medium=paid_social&utm_campaign=1226_%EA%B2%A8%EC%9A%B8%ED%8C%A8%EB%94%A9', doc.getElementById('utm-result').textContent);
  doc.getElementById('camp-channel').value = 'daangn'; doc.getElementById('camp-name').value = '테스트캠페인'; doc.getElementById('camp-spend').value = '10000';
  doc.getElementById('camp-impr').value = '1000'; doc.getElementById('camp-clicks').value = '50'; doc.getElementById('camp-visits').value = '40'; doc.getElementById('camp-out').value = '12'; doc.getElementById('camp-rev').value = '';
  doc.getElementById('campaign-form').dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }));
  ok('admin: 캠페인 계산(CTR 5.00% · CPC 200원 · 수익 미확인 시 순수익 –)', q('#campaign-table tbody tr').length === 1 && doc.getElementById('campaign-table').textContent.indexOf('5.00%') !== -1 && doc.getElementById('campaign-table').textContent.indexOf('200원') !== -1 && doc.getElementById('campaign-table').textContent.indexOf('미확인') !== -1);
  clickTab('settings');
  ok('admin: 설정 폼 초기값(catalog.json)', doc.getElementById('s-viewers-min').value === '1000' && doc.getElementById('s-primary-time').value === '03:00' && doc.getElementById('s-popular-time').value === '20:30');
  clickTab('excluded');
  doc.getElementById('block-id').value = '9999999'; doc.getElementById('block-reason').value = '데모 차단';
  doc.getElementById('blocked-form').dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }));
  ok('admin: 금지 ID 추가', q('#blocked-table tbody tr').length === 1);
  clickTab('history');
  ok('admin: 운영 이력 기록(작업 이력 >= 3)', q('#history-table tbody tr').length >= 3, String(q('#history-table tbody tr').length));
  ok('admin: 렌더 중 JS 오류 0', errors.length === 0, errors.slice(0, 3).join(' | '));
}
const failed = results.filter(r => !r[1]);
console.log('\nSMOKE TOTAL', results.length, 'PASS', results.length - failed.length, 'FAIL', failed.length);
process.exit(failed.length ? 1 : 0);
