# ✅ 오늘의 득템 2단계 — 검증 기록

- **검증 일시**: 2026-12-26 (KST)
- **검증 환경**: Python 3.12.16 · PostgreSQL 파서 `pglast`(pip) · Node v20.18.1 (시스템에 node가 없어 임시 포터블 바이너리를 내려받아 사용, 검증 후 삭제) · `jsdom@24` DOM 스모크 테스트
- **원칙**: 외부 배포·DB 생성·계정 가입·CNAME 변경 없음. 네트워크 요청은 `build_seed.py`·어댑터·프로토타입 모두 0건(쿠팡 스텁은 서명 계산만).

---

## 0. 결과 요약

| 구분 | 도구 | 결과 |
|---|---|---|
| 정적·구조 점검 | `scripts/validate_phase2.py` | **67/67 PASS** (`VALIDATION_static.log`) |
| DOM 스모크 테스트 | `scripts/smoke_test_dom.mjs` (jsdom) | **34/34 PASS** (`VALIDATION_smoke.log`) |
| JS 문법 | `node --check` (app.js · admin.js · worker/index.js) | **3/3 PASS (오류 0)** |
| DDL 구문 | PostgreSQL 파서 `pglast` | **125 statements 파싱 성공** (테이블 14 · 뷰 2 · 함수 7 · 트리거 8 · 정책 4 + DO 블록 정책 12 · 인덱스 24) |
| 시드 교차 검증 | `scripts/build_seed.py` 내장 assert + 별도 점검 | 통과 (아래 1절) |
| 민감 정보 스캔 | `validate_phase2.py` (public·worker·scripts·문서) | **0건** |

---

## 1. `catalog.json` — 실제 검증 데이터만 사용 확인

`python3 scripts/build_seed.py` 실행 결과:

```
[seed] counts: {"ultra_deal": 30, "purchase_popular": 0, "ranking_under_50k": 20, "conditional": 2,
 "published_total": 52, "verified_stock_today": 7, "verified_stock_previous_day": 23,
 "unverified_stock": 22, "verified_available": 20, "verified_limited": 10,
 "conditional_only": 2, "price_verified": 50, "excluded_unverified": 3}
[seed] group counts: {'ultra_deal': 30, 'purchase_popular': 0, 'ranking_under_50k': 20, 'conditional': 2}
[seed] skipped non-product: [(21, '4762541'), (39, '4756090')]   # 무신사머니 상품권 2건(상품 아님)
```

### 그룹별 / 상태별 건수

| 그룹 | 건수 | 가격 상태 | 재고 상태 | 신선도 |
|---|---|---|---|---|
| 초특가 `ultra_deal` | **30** | 30 `verified` | `verified_available` 20 · `verified_limited` 10 | 당일(12-26) 7 · 전일(12-25) 23 |
| 구매 인기 `purchase_popular` | **0** | — | — | 08:14 기준 '보는 중 1,000명+' 0개(최대 867명) → 빈 상태 정직 표시 |
| 5만원 이하 랭킹 `ranking_under_50k` | **20** | 20 `verified`(08:14:56) | **20 `unverified_pending`** | 당일(가격만) |
| 조건부 `conditional` | **2** | 2 `conditional_only`(990원·일반 15,900원) | 2 `unverified_pending` | 당일 |
| **게시 합계** | **52** | 검증 50 + 조건부 2 | 검증 30 · **미확인 22** | — |
| 제외(미확인 차단 후보) | 3 | — | `unverified_blocked` | 12-25 |

### 당일(12-26 08:39~08:53) 옵션창 직접 확인 7건 — 정확한 시각·상태

| goodsNo | 브랜드 | 판매가/할인 | 재고 상태 | 확인 시각(KST) | 구매 가능 | 스크린샷 존재 |
|---|---|---|---|---|---|---|
| 2670700 | 엘무드 | 89,400 / 70% | `verified_limited` | 08:39 | 46 (1/4) | ✅ |
| 4446080 | 메종미네드 | 103,600 / 60% | `verified_limited` | 08:53 | S·M·L (3/3, L 5개) | ✅ |
| 2653653 | 무신사 스탠다드 우먼 | 79,890 / 50% | `verified_limited` | 08:43 | XS·S·M (3/4, M 5개) | ✅ |
| 5568780 | 디스커버리 익스페디션 | 263,400 / 40% | `verified_available` | 08:44 | 90·95·100 (3/5) | ✅ |
| 2098793 | 위더로드 | 58,050 / 55% | `verified_limited` | 08:44 | 230~280 (11/13) | ✅ |
| 1643829 | 세컨모놀로그 | 52,150 / 65% | `verified_limited` | 08:43 | S·M (2/4, M 3개) | ✅ |
| 1451636 | 랩원오원 | 8,320 / 92% | `verified_limited` + `restock_review_required` | 08:47 | 26·28 (2/4) | ✅ |

- 전일(12-25) 확인 23건은 `last_stock_verified_at = 2026-12-25`, `freshness = previous_day`("전일 확인 · 당일 재확인 전")로 표기. 후보 28건 중 당일 재검증된 5건(2670700·4446080·2653653·2098793·1643829)은 당일 값으로 대체.
- 조건부 2건: `7861581`·`7861580` — `conditional_only`, 일반 판매가 15,900원 / 조건부 990원(94%) / 일반 `discount_rate = null`, `stock_check_status = unverified_pending`, `last_stock_verified_at = null`(옵션창 미열람), 이벤트 12.03~12.31·조기 종료·조건 6항 기록. 초특가 그룹과 분리.
- `1451636`: `is_restock_confirmed = false`, `restock_review_required = true`(7절 재입고 확인 규칙).
- 랭킹 20건: 실제 순위 그대로 `[5, 6, 15, 18, 22, 30, 31, 32, 33, 41, 49, 51, 56, 59, 60, 62, 72, 77, 79, 82]`, 모두 판매가 50,000원 이하·가격·순위 원본 일치·재고 미확인. 건너뛴 비상품 2건(21위·39위 무신사머니 상품권) `selection_audit`에 기록.
- **허구 값 0 확인**: 샘플/테스트 문구 0건, `image_url` 없는 상품은 `null`(29개 URL 확인·23개 미확인), 하트·별점·상품평·정상가·성별·카테고리는 원본에 없으면 `null` → 화면에서 "미확인/미공개". 이미지 라이선스는 52개 모두 승인 전(`permission_required` 29 · `unverified` 23), `approved` 0. 제휴 링크 52개 모두 `affiliate_status = none`·`affiliate_url = null`·`meta.affiliate_active = false`.

---

## 2. `schema.sql` 검증

- `pglast.parse_sql` → **125 statements** 구문 성공.
  - `CreateStmt` 14(테이블 14) · `ViewStmt` 2 · `CreateFunctionStmt` 7 · `CreateTrigStmt` 8 · `CreatePolicyStmt` 4(+ DO 블록에서 12개 정책 동적 생성) · `IndexStmt` 24 · `GrantStmt` 16 · `AlterTableStmt` 14(RLS 활성 14) · `CommentStmt` 22 · `CreateExtensionStmt` 1 · `DoStmt` 1.
- 14개 테이블 모두 `enable row level security` 확인: `products`, `product_variants`, `price_history`, `collection_runs`, `run_item_diffs`, `daily_snapshots`, `blocked_products`, `affiliate_links`, `site_settings`, `product_likes`, `outbound_click_events`, `ad_campaigns`, `analytics_daily_summary`, `admin_audit_logs`.
- `products` 필수 31개 컬럼 존재, `unique (source_type, external_id)`, `stock_check_status` 7값·`price_check_status` 4값 체크, `run_item_diffs` 10개 `diff_type`, 뷰 `v_public_catalog`(제외 조건 + `is_stock_unverified`/`is_conditional`/`freshness`)·`v_public_settings`, RPC 3종(`api_toggle_like`·`api_my_likes`·`api_record_click`) 권한 회수/부여, `is_admin()`이 `auth.jwt() -> 'app_metadata' ->> 'role'` 검사, `outbound_click_events`에 IP 원문 컬럼 없음.
- ⚠️ 실제 Postgres 서버가 없어 **실행(적용)은 하지 않음** → 3단계 Supabase 적용 시 최초 검증 항목.

---

## 3. JavaScript 문법·동작

### 3.1 `node --check` (Node v20.18.1)
- `public/app.js` ✅ 오류 0
- `public/admin/admin.js` ✅ 오류 0
- `worker/index.js` ✅ 오류 0 (ESM `export default` → `.mjs`로 복사 후 검사)

### 3.2 jsdom DOM 스모크 테스트 — 34/34 PASS

공개 화면 (`public/index.html` + `app.js` + `catalog.json`):
- 카드 수: 초특가 30 · 구매 인기 0(빈 상태 문구에 `08:14` 명시) · 랭킹 20 · 조건부 2 · **전체 52**
- 상태 배너: "부분 갱신(partial)" · "마지막 옵션 재고 확인 2026-12-26 08:53 KST" · "재고 미확인 22개" 표시
- 미확인 배지 22개 · "정상가 미확인" 문구(랭킹) · 하트/별점 "미확인" 표시
- 조건부 이벤트 조건 박스(12.03~12.31) · 제외 후보 3건 목록
- 이미지: 기본(승인 전) 52개 모두 대체 SVG, msscdn 실제 URL 참조 0개. "이미지 미리보기" 토글 시 `image_url` 있는 29개만 실제 URL, 나머지 23개는 대체 SVG
- 필터: 성별=여성 → 3개 · 구매 가능 → 30개 · 재고 미확인 → 22개 · 15,000원 이하 → 5개(계산 일치) · 찜한 상품 → 1개
- 정렬: 할인율순 첫 카드 1451636(92%) · 낮은 가격순 첫 카드 1451636(8,320원) · 랭킹순 첫 카드 5568780(3위)
- 찜 클릭 → `localStorage` `dailydeal_likes_v1`에 저장, `aria-pressed=true`
- 렌더 중 JS 오류 0

관리자 화면 (`public/admin/index.html` + `admin.js`):
- 대시보드 KPI 6개 · 상품 관리 52행 · 미확인 검수 큐 22행 + 제외 후보 3행 · 제휴 링크 52행
- UTM 링크 생성 결과 `https://dailydeal.kro.kr/share/2670700?utm_source=daangn&utm_medium=paid_social&utm_campaign=1226_...`
- 캠페인 계산: 노출 1,000·클릭 50·비용 10,000원 → CTR 5.00% · CPC 200원 · 수익 미확인 시 순수익 "미확인(–)"
- 설정 폼 초기값: viewers_min 1000 · 03:00 · 20:30 · 금지 ID 추가 1건 · 운영 이력 4건 기록 · JS 오류 0

### 3.3 어댑터·임포터 실행 점검
- `python3 -m py_compile` 4개 파일 통과
- `python3 -m collect_adapters.coupang_partners_stub` → 가짜 자리표시자 자격으로 **네트워크 요청 없이** HMAC 서명 헤더 생성 출력 확인(`dry_run`)
- `manual_verified_importer.py` 테스트(임시 CSV 3행, `--now 2026-12-26T09:30+09:00`):
  - 확인 시각 있는 `verified` 행 2건 채택, **확인 시각 없는 verified 행 1건 거부**("last_price_verified_at 이 없습니다")
  - 1451636 행에 `restock_review_required=True` 자동 부여
  - `--sql`로 products upsert + variants + `on conflict` SQL 생성 확인

---

## 4. 민감 정보·경로 점검

- `public/`·`worker/`·`scripts/`·문서 전체에서 이메일·휴대폰 번호·주민등록번호 형태·JWT(`eyJ…`)·실명/핸들 **0건**.
- `public` HTML에 `Bearer …`·`sk-…`·실제 Supabase 키 하드코딩 없음. `admin` HTML/JS에 `password` 문자열 없음(로그인 폼은 `disabled` 슬롯, `type="text"`).
- 로컬 자산 경로: `index.html` 2개(`styles.css`·`app.js`), `admin/index.html` 3개(`../styles.css`·`admin.css`·`admin.js`) 모두 존재.
- SEO: `rel="canonical"` → `https://dailydeal.kro.kr/`, `og:*`·`twitter:*` 존재. `robots.txt`(`Allow: /`, `Disallow: /admin/`, Sitemap) · `sitemap.xml`(홈, lastmod 2026-12-26).
- 필터 UI: 가격 6단계(5천/1만/1.5만/2만/3만/5만)·할인 3단계(70/80/90)·정렬 9종·상태 4종·성별·카테고리·사이즈 옵션 존재. CSS 그리드 4열→3열→2열.

---

## 5. 브라우저 실화면 검증 — 미실행 (사유 명시)

- `browser_navigate`는 `file://`·localhost를 차단하고, 2단계는 로컬 서버 데몬을 띄우지 않는 규칙이라 **실제 브라우저 스크린샷 캡처는 하지 않았다**. 대신 jsdom으로 DOM 렌더·이벤트·localStorage를 검증했다(3.2절).
- 외부 배포·실제 Supabase 적용·Cloudflare Worker 실동작·`/share/:id` 실제 OG 미리보기·실제 브라우저의 모바일 레이아웃은 **계정·배포 전이라 미검증**(3단계 첫 배포 때 확인).

---

## 6. 완료 / 미완료 / 미검증 구분

### 완료(이번 2단계, 로컬 검증 통과)
- [x] `ARCHITECTURE.md` (26절 매핑·무료 아키텍처·상태 모델·어댑터·RLS·비용·일정)
- [x] `schema.sql` (14 테이블·2 뷰·RPC 3·트리거·RLS·권한, 파서 구문 검증)
- [x] `public/` 공개 프로토타입(단일 스크롤·3그룹+조건부·필터·정렬 9종·찜·대체 SVG·모달·SEO) + `robots.txt`·`sitemap.xml`
- [x] `public/admin/` 관리자 와이어프레임(11탭·로컬 데모 표시·비활성 로그인 슬롯·CSV/JSON 내보내기·UTM·광고 캠페인·미확인 검수 큐·금지 ID)
- [x] `public/data/catalog.json` 실제 검증 데이터 52개(허구 값 0)
- [x] `scripts/build_seed.py`, `scripts/validate_phase2.py`, `scripts/smoke_test_dom.mjs`
- [x] `worker/index.js` + `wrangler.toml.example` (5개 라우트, 시크릿은 자리표시자만)
- [x] `scripts/collect_adapters/` (`base.py`, `manual_verified_importer.py`, `coupang_partners_stub.py`)
- [x] `.github/workflows/daily-sync.yml.example` (03:00 KST / 20:30 KST / 주 1회 keepalive / 실패 알림)
- [x] `DEPLOYMENT_AND_MIGRATION.md`

### 미완료 · 3단계 이후 (운영자 결정·계정 필요)
- [ ] Cloudflare·Supabase·GitHub 계정 준비 및 실제 배포
- [ ] Supabase에 `schema.sql` 적용과 시드 적재(실행 검증)
- [ ] Worker 배포 + `/api/like`·`/api/click`·`/share/:id` 실제 동작 검증
- [ ] 3단계 `scripts/run_daily_sync.py`(선정·중복제거·diff·snapshot·운영 보고 생성) 구현과 3회 자동 갱신
- [ ] 오전 8시 운영 보고 전달(이메일/알림 경로)
- [ ] 제휴 프로그램(무신사 큐레이터·쿠팡파트너스) 가입·승인 후 링크 반영
- [ ] 5단계 7일 안정성 테스트, `dailydeal.kro.kr` CNAME 전환(운영자 승인 필수)
- [ ] `1451636` 재입고 확인 처리(운영자), 구매 인기 임계값·20:30 수집 결과 검토

### 미검증(사유)
- 실제 무신사 협의/데이터 이용 동의 가능성 ⚪ (문의·가입은 2단계 범위 외)
- 무신사 자동 수집의 상시 실행 가능성 — 약관·robots상 시도하지 않음(의도적)
- 쿠팡파트너스 Open API 호출 한도 공식 문서 재확인 ⚪
- kro.kr 만료·연장 주기, Vercel Pro 요금 ⚪ (1단계와 동일)
- 990원 이벤트 대상자(최근 1년 구매 이력) 여부 — 로그인 계정 영역, 비로그인 불가 ⚪

---

## 7. 재현 명령

```bash
cd /workspace

# 1) 시드 생성 (실제 검증 파일만 읽음)
python3 scripts/build_seed.py

# 2) 정적·구조 점검 (pglast·node 필요)
pip install --target /tmp/pycheck pglast
PYTHONPATH=/tmp/pycheck NODE_BIN=$(which node) \
  python3 scripts/validate_phase2.py

# 3) DOM 스모크 테스트 (jsdom 필요)
mkdir -p /tmp/domcheck && cd /tmp/domcheck && npm install jsdom@24
node /workspace/scripts/smoke_test_dom.mjs
```

- 원문 로그: `VALIDATION_static.log`, `VALIDATION_smoke.log`
