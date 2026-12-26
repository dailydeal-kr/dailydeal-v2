# 🏗️ 오늘의 득템(Daily Deal) 2단계 — 독립 무료 스택 설계서

- **작성**: 2026-12-26 (KST) · 2단계 설계·프로토타입 (로컬 산출물만, 외부 배포·가입·DB 생성 없음)
- **근거 자료**: `memory/history/records/2966.txt`(작업지시서 1~26절), `work/dailydeal-v2-phase1/feasibility.md`(1단계 검증), `work/dailydeal-v2-phase1/raw/rank_199_000_all_parsed.json`, `downloads/highprice-winter/candidates.json`
- **확정 사항(운영자)**:  "제시한 무료 독립 구조(Cloudflare+Supabase)와 재고 미확인 분리 기준으로 2단계 설계를 시작해 주세요." (`[독립 구조 착수]`)
- **지키는 경계**: 기존 라이브 사이트(`dailydeal.kro.kr` · `daily-deal-pick.immenseaphid3.chatgpt.site`)는 **절대 수정·종료하지 않음**. 무신사 자동 크롤링/우회 없음. 가짜 데이터 없음.

---

## 0. 한눈에 보기

```
[소비자] ── https://dailydeal.kro.kr ── Cloudflare Pages (정적: public/)
                                           │  index.html · styles.css · app.js · data/catalog.json
                                           │  /share/:id ─┐
                                           ▼             ▼
                                  Cloudflare Workers (Free) — worker/index.js
                                   GET /api/catalog · POST /api/like · POST /api/click · GET /api/health
                                           │  Supabase REST(anon key + RLS) / RPC
                                           ▼
                                  Supabase (Free, PostgreSQL 15)
                                   v_public_catalog(공개 뷰) · products · product_variants · price_history
                                   collection_runs · run_item_diffs · daily_snapshots · blocked_products
                                   affiliate_links · site_settings · product_likes · outbound_click_events
                                   ad_campaigns · analytics_daily_summary · admin_audit_logs
                                           ▲  service_role (서버 적재 전용)
                                           │
                          GitHub Actions (public 저장소 = 무료) — .github/workflows/daily-sync.yml.example
                           · 03:00 KST 정기 갱신 · 20:30 KST 구매 인기 수집 · 주 1회 Supabase keepalive
                           · 입력: 사람이 브라우저에서 확인한 결과(manual_verified_importer) 또는 공식 API(쿠팡파트너스, 승인 후)
                           · 실패 시 이슈/웹훅 알림, 마지막 정상 데이터 보존

[운영자] ── /admin/ (정적 와이어프레임) ── Supabase Auth (app_metadata.role = admin) + RLS is_admin()
```

**핵심 설계 결정 5가지**

1. **무신사 자동 수집은 설계에 넣지 않는다.** 1단계에서 약관 제11조②9·제44조②와 `robots.txt`(`User-agent: * → Disallow: /`), 상세·옵션 API 서버 403(브라우저에서만 확인 가능)을 확인했다. 그래서 데이터 입력 경로는 ① 사람이 브라우저에서 확인한 결과를 안전하게 받는 수동 검증 임포터, ② 쿠팡파트너스 등 **공식 Open API**(승인 후) 어댑터로 설계했다. "자동으로 긁어오기" 대신 "자동으로 검증·선정·게시·보고하기"에 자동화를 집중한다.
2. **재고 미확인을 성공으로 섞지 않는다.** `stock_check_status`·`price_check_status` 상태 기계와 `v_public_catalog` 뷰, 실행 상태(`complete`/`partial`/`failed`) + `unverified_stock_count` 분리, 실패 시 `last_*_verified_at` 불변 규칙.
3. **조건부 할인(990원 이벤트)은 일반 상품과 완전 분리** (`conditional_only`, 별도 그룹 `conditional`, 별도 배지·약관 박스).
4. **이미지 저작권은 "승인 전 미게시"로 기본값** (`image_license_status = permission_required`, 공개 화면은 대체 SVG, `/share/:id`의 `og:image`도 `approved`일 때만).
5. **월 0원 독립 스택**: Cloudflare Pages(정적 무료) + Workers Free + Supabase Free + GitHub Actions public + 현 `dailydeal.kro.kr` 유지. Vercel Hobby는 약관상 비상업 한정이라 **제외**.

---

## 1. 작업지시서 1~26절 1:1 매핑

판정 범례: ✅ 가능(이번 2단계에서 설계·구현 완료) · 🟡 조건부(제약·사람 확인·승인 후) · 🔁 불가 → 대체 설계 · ⚪ 미확인(배포·계정 필요)

| 절 | 요구사항 | 판정 | 이번 2단계 산출물 / 근거 | 남은 것 |
|---|---|---|---|---|
| 1 | 프로젝트 목적·독립 운영 | ✅ | 이 문서 0·2절. 기존 사이트 무수정 | — |
| 2 | AI 작업 기본 원칙(실데이터만, 실패를 성공으로 보고 금지) | ✅ | `scripts/build_seed.py`가 실제 검증 파일만 읽고 교차 확인(스크린샷 존재·문서 기록). `catalog.json`은 허구 값 0 | — |
| 3 | 홈페이지 디자인(로고·문구·갱신시각·3그룹 스크롤·반응형 4/2~4/2열·접이식 필터) | ✅ | `public/index.html`, `styles.css`, `app.js` | 실브라우저 화면 캡처(배포 후) |
| 4 | 상품 카드 표시 정보 20항목 | ✅ | 카드 렌더러 `app.js` `cardHtml()` — 20항목 전부, 없는 값은 "미확인/미공개" | — |
| 5 | 초특가 자동 선정(20~40개, 70/80/90% 우대 등) | 🟡 | 선정 규칙 `collect_adapters/base.py`·`site_settings` 임계값. 이번 시드: 초특가 30개(당일 검증 7 + 전일 23) | 자동 후보 발굴은 공식 API 승인(쿠팡 등) 후 |
| 6 | 실제 구매 가능 여부·사이즈별 재고 확인 | 🟡 | 상태 모델(3.1절), 옵션창 확인 7건(12/26 08:39~08:53) 반영. 서버 자동 수집 불가(403·약관) → 수동 검증 임포터 경로 | 무인 자동 재고 확인은 미성립(1단계 결론) |
| 7 | 조건부 할인 관리(990원 이벤트, 1451636 재입고 규칙) | ✅ | `conditional` 그룹(7861581·7861580, `conditional_only`), 이벤트 조건·기간(12.03~12.31), 1451636 `restock_review_required=true` | 990 이벤트 대상자 판정은 로그인 계정 영역(비로그인 불가) |
| 8 | 구매 인기 상품(보는 중 1,000명+, 관심도 순) | 🟡 | 그룹·계산식·정렬 구현. **08:14 실측 0개 → 정직하게 0개 표시**, 20:30 KST 수집 시각 추가 제안 | 저녁 수집 실행(3단계) |
| 9 | 5만원 이하 무신사 전체 인기 랭킹 20개 | ✅ | 08:14 랭킹 203개 중 56개(≤5만) → 상품권 2개 제외 → 20개 선정(`selection_audit`). 전부 `unverified_pending`(재고 미확인) | 자동 갱신은 공식 경로 확보 후 |
| 10 | 가격 경쟁력 비교(네이버·쿠팡·공식몰) | 🔁 | 동일 상품 확인 전에는 비교 표시 금지 규칙만 반영. 공식 API 없는 무신사 단독 비교는 불가 | 쿠팡파트너스 Open API 승인 후 어댑터(`coupang_partners_stub.py`) |
| 11 | 상품 검색·필터(가격 7·할인율 4·정렬 9) | ✅ | `app.js` 필터·정렬 9종 + `filters` UI | — |
| 12 | 찜하기·관심도 분석(회원가입 없음, 중복 방지, 무신사 하트와 분리) | ✅(설계) | `localStorage` 찜 + Worker `/api/like` 어댑터, `product_likes(product_id, device_token_hash)` 유니크, `self_like_count` 트리거 | 서버 집계는 배포 후 |
| 13 | 상품 DB(필드 전체 + 가격이력 + 스냅샷) | ✅ | `schema.sql` 14개 테이블·뷰·인덱스·트리거·RLS | Supabase 적용(배포 시) |
| 14 | 매일 새벽 3시 자동 갱신(무인, 상태 구분) | 🟡 | `collection_runs` 상태 모델, `daily-sync.yml.example`(03:00 KST = 18:00 UTC), keepalive | 3단계: 자동 선정·적재 스크립트 + 실제 활성화 |
| 15 | 품절·가격 변경 관리(10가지 구분, 실패 시 날짜 유지) | ✅ | `run_item_diffs` 10종, `diff_against_previous()`, `merge_failed_check()` | 실제 실행 이력은 배포 후 |
| 16 | 관리자 페이지(기능 22개, 로그인·권한) | ✅(와이어프레임) | `public/admin/index.html`+`admin.js` 11개 탭, Supabase Auth 슬롯, `admin_audit_logs` | 실 로그인·DB 연결은 배포 후 |
| 17 | 방문자·광고 효과 분석(지표·유입 채널·UTM) | ✅(설계) | `outbound_click_events`·`ad_campaigns`·`analytics_daily_summary`, `/api/click`, UTM 생성기 | 실제 집계는 배포 후 |
| 18 | 제휴 마케팅 수익(승인 전 미표시, 링크 구분, 대가성 표시) | 🟡 | `affiliate_links`·`affiliate_status`, `affiliate_active=false`, 하단 대가성 문구 자리 | 무신사 큐레이터·쿠팡파트너스 승인(운영자) |
| 19 | 광고·홍보(공유 OG, UTM 링크, 채널) | 🟡 | `/share/:id` 동적 OG, UTM 채널 10종, 광고 캠페인 기록 | 광고 게시·비용 집행은 운영자 사전 승인 |
| 20 | 매일 오전 8시 운영 보고 | ⚪ | `collection_runs.report` jsonb 슬롯, 보고 항목 정의(9절) | 보고 생성·전달(이메일/알림)은 3단계 |
| 21 | 기존 실패 기능 ①~⑧ | 🟡 | 10절 대응표 | 일부는 공식 API·승인에 종속 |
| 22 | 독립 기술 시스템 구성 | ✅ | 이 문서 2절 | — |
| 23 | 도메인·홈페이지 공개(HTTPS·SEO·사이트맵·OG) | 🟡 | `robots.txt` · `sitemap.xml` · SEO 메타 · `/share/:id` · `DEPLOYMENT_AND_MIGRATION.md` 전환·롤백 절차 | CNAME 전환은 운영자 승인 필수 |
| 24 | 단계별 구축·검증(1→5단계) | ✅(2단계)/⚪(3~5) | 8절 일정표, `VALIDATION.md` | 3단계 이후 |
| 25 | 최종 납품·인수 조건 | 🟡 | 현재 2단계까지 산출물 존재. 나머지 항목은 `VALIDATION.md` 체크리스트 | 배포 후 |
| 26 | AI 최종 지시(핵심 5과제) | 🟡 | 11절 현재 위치 | 3단계 자동 발굴·보고 |

---

## 2. 월 0원 독립 운영 아키텍처

### 2.1 구성 요소

| 계층 | 서비스 | 이 구조에서 하는 일 | 이번 산출물 |
|---|---|---|---|
| 정적 프론트 | **Cloudflare Pages (Free)** | `public/` 정적 호스팅(HTML·CSS·JS·`data/catalog.json`), 커스텀 도메인 `dailydeal.kro.kr`, 자동 HTTPS | `public/` 아래 전부 |
| API | **Cloudflare Workers (Free)** 또는 Pages Functions | `/api/catalog`(공개 뷰 캐시 60초) · `/api/like`(기기 토큰 해시) · `/api/click`(UTM 이벤트) · `/api/health` · `/share/:id`(동적 OG) | `worker/index.js`, `worker/wrangler.toml.example` |
| DB | **Supabase Free** (PostgreSQL 15) | 상품·이력·실행·제휴·광고·통계·관리로그. 공개 뷰 + RLS | `schema.sql` |
| 배치 | **GitHub Actions** | 03:00 KST 갱신, 20:30 KST 구매 인기 수집, 주 1회 Supabase keepalive, 실패 알림 | `.github/workflows/daily-sync.yml.example` |
| 수집 입력 | **수동 검증 임포터** / 공식 API 어댑터 | 사람이 확인한 결과 CSV/JSON 안전 반영, 쿠팡파트너스 공식 API 스텁 | `scripts/collect_adapters/` |
| 도메인 | **kro.kr (내도메인.한국)** | 현 `dailydeal.kro.kr` CNAME 변경만으로 연결(운영자 승인 후) | `DEPLOYMENT_AND_MIGRATION.md` |
| 시드 | 로컬 스크립트 | 실제 검증 데이터만으로 `catalog.json` 생성 | `scripts/build_seed.py` |

### 2.2 공개 요청 흐름

1. 첫 방문: Pages가 `index.html`·`app.js`·`data/catalog.json`(177KB, gzip 후 훨씬 작음)을 제공. **정적 자산 요청은 무료·무제한**이라 Supabase 요청을 쓰지 않는다.
2. 찜/클릭: `app.js`가 `window.DAILYDEAL_API_BASE`가 설정된 경우에만 `/api/like`·`/api/click` 호출. 설정 전(로컬 프로토타입)에는 localStorage만 사용.
3. Worker `/api/catalog`는 Supabase `v_public_catalog`를 읽어 60초 캐시(Cloudflare Cache API). RLS로 공개 행만 보인다.
4. `/share/:id`는 `v_public_catalog` 조회 → OG 메타 HTML. 이미지는 `image_license_status='approved'`일 때만 `og:image`로 노출.

### 2.3 스택 선택과 제외 이유

| 후보 | 판단 | 근거(1단계 확인) |
|---|---|---|
| Cloudflare Pages Free | ✅ 채택 | 정적 요청 무료·무제한, 빌드 500회/월, 파일 20,000개, 커스텀 도메인 100개. 수익형 정적 사이트에 제한 없음 |
| Cloudflare Workers Free | ✅ 채택 | 100,000 요청/일, CPU 10ms. API 프록시·찜·클릭 집계 규모에 충분 |
| Supabase Free | ✅ 채택 | DB 500MB, egress 5GB/월, 프로젝트 2개, 7일 비활성 시 일시정지 → 매일 배치·keepalive로 유지. 자동 백업 없음(별도 백업) |
| GitHub Actions (public 저장소) | ✅ 채택 | public 표준 러너 무료·무제한. private이면 월 $12 포함량(≈2,000분) |
| **Vercel Hobby** | ❌ 제외 | 약관 제4조 "personal or non-commercial use" 한정 → 광고·제휴 수익 사이트는 유료 Pro 필요 |
| ChatGPT Sites(현재) | ❌ 교체 대상 | "ChatGPT 비종속" 원칙. 현 사이트는 전환·검증 완료 전까지 그대로 유지 |

### 2.4 저장소 public / private 선택 (운영자 결정 필요)

| 항목 | public | private |
|---|---|---|
| Actions 비용 | 무료·무제한 | 월 $12 포함량(≈2,000분). 하루 1회 2분 → 월 ~60분으로 여유 |
| 코드 노출 | 누구나 열람(비밀값 없음이 전제) | 비공개 |
| 주의 | `data-inbox/` 검수 결과·백업 JSON을 커밋하지 않는다 | 비용 발생 가능. 결제수단 없으면 한도 초과 시 차단 |
| 권고 | **public + 비밀값 0 + 백업은 비공개 보관** | 예산 허용 시 private |

---

## 3. 재고 미확인 분리 상태 모델

### 3.1 가격·재고 확인 상태

**`price_check_status`** (`products.price_check_status`)

| 값 | 의미 | 공개 화면 처리 | `last_price_verified_at` |
|---|---|---|---|
| `verified` | 현재 일반 판매가를 확인 | 정상 표시 | 이번 확인 시각으로 갱신 |
| `unverified_error` | 확인 시도 중 일시 오류 | "가격 미확인" 배지, 구매 단정 안 함 | **덮어쓰지 않음(기존 유지)** |
| `unverified_blocked` | 접근 차단(CAPTCHA·403 등) | 공개 뷰에서 **제외** | **덮어쓰지 않음** |
| `conditional_only` | 일반 판매가와 별개인 조건부 가격만 확인 | `conditional` 그룹·전용 배지, 일반 가격과 분리 | 조건 확인 시각 |

**`stock_check_status`** (`products.stock_check_status`)

| 값 | 의미 | 공개 화면 | `last_stock_verified_at` |
|---|---|---|---|
| `verified_available` | 옵션창에서 구매 가능 옵션 확인(여유 있음) | "구매 가능"(초록) | 갱신 |
| `verified_limited` | 구매 가능하나 수량 한정(‘N개 남음’ ≤5, 구매 가능 옵션 1개, 또는 전체의 절반 이하) | "구매 가능 · 수량 한정"(노랑) | 갱신 |
| `verified_sold_out` | **명시적 품절**(구매 가능 옵션 0) | **즉시 숨김**(뷰 제외) → `sold_out_hidden` diff | 갱신(사실 기록) |
| `verified_largest_only` | 가장 큰 사이즈만 남음 | **제외**(뷰 제외) → `criteria_removed` diff | 갱신 |
| `unverified_blocked` | 차단으로 미확인 | 공개 뷰 **제외**(후보 제외 목록) | **덮어쓰지 않음** |
| `unverified_error` | 일시 오류로 미확인 | "재고 미확인 · 확인 오류" 배지 유지 | **덮어쓰지 않음** |
| `unverified_pending` | 옵션창을 열지 않아 미확인(랭킹·조건부 상품) | "재고 미확인" 배지, **구매 가능 단정 안 함** | null 유지 |

**분류 규칙 (`base.classify_stock_status`)**: 구매 가능 옵션 0 → `verified_sold_out` / 구매 가능 집합 == {최대 사이즈} → `verified_largest_only` / ‘N개 남음’ ≤5 또는 구매 가능 옵션 1개 또는 전체의 ≤50% → `verified_limited` / 그 외 → `verified_available`.

**실패 처리 원칙**
- 실패한 검증은 `last_price_verified_at`·`last_stock_verified_at`을 **절대 덮어쓰지 않는다**(`base.merge_failed_check`, `manual_verified_importer`가 실패 상태에 확인 시각을 넣으면 거부).
- 명시적 품절만 즉시 숨김. 미확인 상품은 삭제하지 않고 배지·`is_stock_unverified` 플래그·필터("재고 미확인")로 분리한다.
- `v_public_catalog`에서 제외되는 조건: `is_visible=false`, `exclude_reason is not null`, `sale_status in (sold_out, ended)`, `stock_check_status in (verified_sold_out, verified_largest_only, unverified_blocked)`, `price_check_status='unverified_blocked'`.

### 3.2 조건부 할인 분리 (작업지시서 7절)

| 항목 | 규칙 |
|---|---|
| 그룹 | `groups = {conditional}` — `ultra_deal`/구매 인기/랭킹과 **상호 배타**. 상품 ID 중복 제거 시 조건부 상품도 제외 대상 |
| 가격 필드 | `normal_price=15,900`, `sale_price=15,900`(일반 판매가), `conditional_price=990`, `conditional_discount_rate=94`, `discount_rate=null`(일반 할인 없음) |
| 유효기간 | `event_reference`(12.03~12.31, 소진 시 조기 종료). 조건·기간이 확인되지 않으면 게시하지 않음 |
| 공식 조건(확인 원문) | 무신사 스탠다드 온라인 첫 구매 또는 최근 1년 구매 이력 없는 고객 / 최소 1천원 이상 함께 구매(장바구니·팝업 경유) / 1회 최대 1개 / 속옷류 환불·교환 불가 |
| 표시 | 카드에 "조건부 할인" 배지 + "일반 판매가 기준 · 조건 충족 시 990원(94%)" 문구, 그룹 상단에 공식 조건 박스. **990원을 일반 판매가처럼 표시하지 않음** |
| 검증 불가 | 대상자(최근 1년 구매 이력) 판정은 로그인 계정 데이터 → 비로그인 검증 불가(화면에 명시) |
| `1451636` 규칙 | 실제 재입고 확인 전 재등록 금지. 12-26 08:47 현재 판매중·26·28 구매 가능이지만 무신사가 "재입고"라고 명시하지 않았으므로 `is_restock_confirmed=false`, `restock_review_required=true`로 표시하고 운영자 확인 대상(관리자 대시보드)으로 둔다. 임포터는 `is_restock_confirmed=true` 없이는 재입고 재등록(`restocked`)으로 처리하지 않는다 |

### 3.3 이번 시드의 실제 상태 분포 (`public/data/catalog.json`)

| 그룹 | 개수 | 가격 상태 | 재고 상태 | 신선도 |
|---|---|---|---|---|
| 초특가 `ultra_deal` | **30** | 30 `verified` | 오늘: `verified_available` 1(5568780) + `verified_limited` 6 / 전일: `verified_available` 19 + `verified_limited` 4 | 오늘 확인 7 · 전일(12-25) 확인 23 |
| 구매 인기 `purchase_popular` | **0** | — | — | 08:14 실측 기준 충족 0개(최대 867명) |
| 5만원 이하 랭킹 `ranking_under_50k` | **20** | 20 `verified`(08:14:56) | 20 `unverified_pending` | 오늘(가격만) |
| 조건부 `conditional` | **2** | 2 `conditional_only` | 2 `unverified_pending` | 오늘 |
| 합계 게시 | **52** | 가격 검증 50 + 조건부 2 | 재고 검증 30 · 미확인 22 | — |
| 제외(미확인 후보) | 3 | — | `unverified_blocked`(상세 접근 차단) | 12-25 |

---

## 4. 실행 상태 모델 (작업지시서 14절)

| 상태 | 조건 (`base.compute_run_status`) | 공개 화면 |
|---|---|---|
| `complete` | 세 상품 그룹 검증·저장 성공, `stock_verified == price_verified` | 정상 배너(초록) |
| `partial` | 일부 그룹만 성공, 또는 가격 검증은 됐지만 재고·일부 그룹 미완 | "부분 갱신(partial)" 경고 배너 + 사유 |
| `failed` | 필수 접근·검증 실패(가격 검증 0건 포함) | 실패 배너 + **마지막 정상 데이터 유지** |

- `collection_runs.unverified_stock_count`(및 `stock_unverified_count`)는 `status`와 **별도**로 기록.
- 이번 시드: `run_status = partial` — 사유 "초특가 7개만 당일 옵션창 검증, 23개는 전일 확인값, 구매 인기 0개(수집 실패 아님), 랭킹 20개 가격만 검증", `unverified_stock_count = 22`.
- **stale 배너 규칙**: `last_success_at`이 없거나 `stale_days`(기본 2일) 이상 지났으면 공개 상단 배너에 "마지막 정상 갱신 이후 N일 경과 — 가격·재고가 오래되었습니다" 표시. 개별 상품은 `freshness`(today/previous_day/stale)로 표시.
- 검증되지 않은 상품의 확인 날짜를 현재 날짜로 바꾸지 않는다.
- 실패해도 마지막 정상 데이터는 보존: `products`는 업서트 전에 이전 값을 `run_item_diffs.before_state`, `daily_snapshots.payload`로 남기고, 실패 상태에서는 확인 시각을 건드리지 않는다.

---

## 5. 구매 인기 지표 시간대 대책 (작업지시서 8절)

**1단계 실측**
- 2026-12-26 08:14:56 KST(전체 203개): 보는 중 표시 113개, 구매 중 표시 3개, 둘 다 3개, **보는 중 1,000명 이상 0개**(최대 867명·10위 디미트리블랙)
- 2026-12-25 20:45:36 KST(1페이지 101개): 보는 중 101개, 구매 중 26개, **1,000명 이상 9개**(최대 3.5천명)

**대책**
1. **수집 시각 2회**: 기본 03:00 KST(정기) + **20:30 KST(구매 인기 전용)**. `daily-sync.yml.example`에 두 cron(18:00 UTC / 11:30 UTC) 반영, `site_settings.schedule.popular_kst='20:30'`.
2. **설정 가능한 임계값**: `purchase_popular_viewers_min`(기본 1,000), `purchase_popular_target_max`(20). 임계값 미달이면 **0개로 정직하게 표시**(빈 상태 안내에 실측값 명시). 임의로 채우지 않는다.
3. **계산식**: `구매 관심도 = 구매 중인 사람 수 ÷ 보고 있는 사람 수 × 100` (`products.purchase_interest` 생성 컬럼·`base.compute_purchase_interest`). 두 수치가 모두 확인된 상품만 후보. **"전환율"·"판매량" 표현 금지**(UI 툴팁·약관에도 명시). `3.5천명` 같은 반올림 표기는 근삿값으로만 다룬다.
4. **정렬**: 구매 관심도 내림차순. 값이 없으면 정렬에서 뒤로.

---

## 6. 멀티 소스 어댑터 구조

`source_type`: `musinsa` · `coupang_api` · `naver` · `official_brand` · `manual` — `products.source_type` 체크 제약과 동일.

```
scripts/collect_adapters/
  base.py                      SourceAdapter(ABC)
                                 fetch_candidates()  / verify_price() / verify_stock() / capabilities()
                                 + 선정·비교 순수 함수: compute_purchase_interest, is_largest_size_only,
                                   classify_stock_status, select_purchase_popular, select_ranking_under_50k,
                                   diff_against_previous, merge_failed_check, compute_run_status, needs_stale_banner
  manual_verified_importer.py  사람이 브라우저에서 확인한 CSV/JSON → 검증 → products/variants/diff + SQL 초안
  coupang_partners_stub.py     공식 Open API(HMAC 서명) 스텁: products/search, deeplink. 승인 전 NotConfiguredError
  __init__.py
```

- **`musinsa` 자동 수집 어댑터는 만들지 않는다** — 약관·robots 위반이므로 `fetch_candidates` 구현 대상이 아니다. 무신사 데이터는 `manual_verified_importer`(사람 확인)와 시드(`build_seed.py`)로만 들어온다.
- **`coupang_api`**: 최종 승인 후 `COUPANG_ACCESS_KEY/SECRET_KEY`가 있으면 `fetch_candidates`를 구현한다. 공식 응답에는 옵션 재고가 없으므로 항상 `stock_check_status='unverified_pending'`, `affiliate_status='approved'`일 때만 제휴 딥링크를 `affiliate_links`에 저장.
- **`naver` / `official_brand`**: 공식 API·제휴 API가 확인되면 같은 인터페이스로 구현. 확인 전에는 `auto_collect_allowed=False`.
- **`manual`**: 관리자 페이지의 수동 등록/검수 반영(와이어프레임에 폼 포함).

**임포터 검증 규칙(실행 확인)**: 확인 시각 없는 `verified` 거부 / 실패 상태에 확인 시각 기록 거부 / 미래 시각 거부 / 옵션 결과 없는 `verified_*` 거부 / `verified_sold_out`인데 구매 가능 옵션 존재 거부 / `verified_largest_only` 일관성 검사 / `conditional_only`는 조건·일반가·확인 시각 필수 / `image_license_status='approved'`는 승인 근거 필수.

---

## 7. 저작권·약관·보안·개인정보 설계

### 7.1 무신사 약관·저작권 대응

| 위험 | 근거(1단계 확인) | 설계 대응 |
|---|---|---|
| 자동 수집 | 통합약관 제11조②9(사전 동의 없는 로봇·스크립트 수집 금지), `robots.txt` `User-agent: * → Disallow: /` | 자동 크롤러 없음. 사람 확인 결과 임포터 + 공식 API만 |
| 영리 이용 | 제44조②(지식재산권 정보의 사전 승낙 없는 영리 이용 금지) | 배포 전 무신사 협의/동의 또는 공식 제휴(큐레이터·쿠팡) 경로 확보를 **운영자 결정 사항**으로 명시(12절). 그 전까지 프로토타입은 로컬 전용 |
| 상품 이미지 | 큐레이터 약관: 회사 제공 이미지 무단 사용 금지(사용 허용 조항 미확인) | `image_license_status`(기본 `permission_required`) · 공개 화면 대체 SVG · `image_display_mode='placeholder_until_approved'` · 승인 전 미리보기는 로컬 토글 · `/share/:id`의 `og:image`는 `approved`만 |
| 상표 | — | 하단 "무신사 공식 사이트가 아니며 상표는 각 권리자에게 있음" 문구 |

### 7.2 RLS 정책 요약 (`schema.sql`)

| 테이블/뷰 | anon | authenticated(비관리자) | authenticated + `app_metadata.role='admin'` |
|---|---|---|---|
| `v_public_catalog` (`security_invoker`) | SELECT(공개 행만) | SELECT(공개 행만) | 전체(뷰 통해 공개 행) |
| `products` | SELECT 정책(노출·비차단·비품절) | 동일 | ALL (`is_admin()`) |
| `site_settings` | SELECT `is_public=true` | 동일 | ALL |
| `v_public_settings` | SELECT | SELECT | SELECT |
| `product_variants`·`price_history`·`collection_runs`·`run_item_diffs`·`daily_snapshots`·`blocked_products`·`affiliate_links`·`product_likes`·`outbound_click_events`·`ad_campaigns`·`analytics_daily_summary`·`admin_audit_logs` | **권한 없음** | 정책 없음(거부) | ALL (`is_admin()`) |
| 쓰기 RPC | 실행 가능: `api_toggle_like`·`api_my_likes`·`api_record_click` | 동일 | 동일 |

- `anon`은 테이블 직접 INSERT 권한이 없고 RPC(`security definer`, `search_path=public` 고정)로만 찜·클릭을 기록한다.
- `service_role`은 Worker 서버·배포 배치에서만 사용, 브라우저·저장소에 노출하지 않는다.

### 7.3 관리자 인증

- Supabase Auth 이메일 로그인 → 운영자 계정의 `app_metadata.role='admin'` 지정 → `public.is_admin()`이 JWT를 검사.
- 관리자 UI(`public/admin/`)는 로그인·DB 연결 전 **로컬 데모 모드**임을 화면에 표시하고, 로그인 폼은 비활성 슬롯(하드코딩 비밀번호 없음).
- 모든 관리자 변경은 `admin_audit_logs`에 기록(와이어프레임 데모에서도 작업 이력 표로 확인 가능).

### 7.4 비회원 찜 중복·남용 방지

1. 브라우저가 무작위 `device_token`(UUID) 생성 → `X-Device-Token` 헤더로 전송.
2. Worker가 `SHA-256(LIKE_HASH_SALT + '|' + token)` 해시만 DB에 전달 → **원문 토큰·IP 저장 없음** (`product_likes.device_token_hash`, 16~128자 체크).
3. `unique(product_id, device_token_hash)`로 중복 차단 + `api_toggle_like`가 공개 상품만 허용.
4. Worker 레이트리밋: 같은 해시 분당 20회(찜)/120회(클릭) — isolate 메모리(또는 선택적 KV). 전 지점 공통 보호는 Cloudflare 대시보드 Rate limiting 규칙 권장(KV Free 쓰기 1,000/일 한도 주의).
5. 본문 4KB 제한·UUID 형식 검사·이벤트 타입 화이트리스트.

### 7.5 최소 개인정보

- 회원가입 없음. 수집: 익명 기기 토큰 **해시**, 찜한 상품 ID, 이벤트(상품 ID·UTM·기기 유형·경로). **이름·전화·이메일·IP 원문·회사명 미수집**.
- `outbound_click_events`에 IP 컬럼 자체가 없다. `referrer_host`만 선택 저장.
- 개인정보처리방침·이용안내·이미지 안내 모달을 `index.html`에 포함.

### 7.6 제휴 대가성 문구 위치

1. 공개 하단(`#affiliate-disclosure`, `meta.affiliate_disclosure`) — "제휴 프로그램을 통해 … 수수료를 받을 수 있음, 승인 전에는 제휴 링크 미적용".
2. 이용안내 모달 5항.
3. `/share/:id` 하단 문구.
4. 관리자 제휴 탭에서 문구 편집(`site_settings` `public.affiliate_disclosure`).
- `affiliate_active=false` 동안에는 어떤 카드에도 제휴 URL을 노출하지 않는다(`v_public_catalog.public_affiliate_url`은 `affiliate_status='approved'`일 때만 값).

---

## 8. 비용·무료 한도·업그레이드 임계치

| 서비스 | 무료 한도(1단계 확인) | 이 구조의 사용량(가정) | 업그레이드 임계치 | 다음 단계 |
|---|---|---|---|---|
| Cloudflare Pages Free | 빌드 500/월, 파일 20,000개, 정적 요청 무제한 | 하루 1~3 빌드 → 월 30~90 | 빌드 >500/월(하루 16회+) | Pro(요금 ⚪ 확인 필요) |
| Cloudflare Workers Free | 100,000 요청/일, CPU 10ms/호출 | 찜·클릭·catalog: 일 1만 PV 가정 시 ~2~3만 요청 | 일 100,000 요청 초과(Error 1027) | Workers Paid $5/월 |
| Supabase Free | DB 500MB, egress 5GB, MAU 50k, 프로젝트 2, 7일 비활성 정지, 자동 백업 없음 | 테이블 14개·52상품·일별 스냅샷 → 수 MB. 공개 정적 파일은 Pages가 제공 | DB >500MB(수년) · egress >5GB/월 · 정지 면제·백업 필요 | Pro $25/월 |
| GitHub Actions | public 표준 러너 무료·무제한 / private 월 $12 포함량(≈2,000분) | 하루 1~2회 × 2분 → 월 60~120분 | private에서 월 2,000분 초과 | public 유지 권장 |
| kro.kr 도메인 | 무료 3차 도메인(CNAME 지원) | 현 `dailydeal.kro.kr` | 만료·연장 정책 미확인 ⚪ | 유료 도메인 이전은 운영자 결정 |
| **월 합계** | **0원** | | | |

---

## 9. 3단계 이후를 위한 운영 보고(20절) 슬롯

`collection_runs.report` jsonb에 다음 구조로 기록하고, 3단계에서 이메일/알림으로 전달한다.

```json
{
  "report_date": "2026-12-27",
  "yesterday": {"from": "2026-12-26T00:00:00+09:00", "to": "2026-12-27T00:00:00+09:00"},
  "today_so_far": {"until": "2026-12-27T08:00:00+09:00"},
  "products": {"scanned": 0, "candidates": 0, "price_verified": 0, "stock_verified": 0, "unverified_stock": 0,
               "new": 0, "kept": 0, "price_changed": 0, "sold_out_hidden": 0, "women": 0,
               "ultra_deal": 0, "purchase_popular": 0, "ranking_under_50k": 0, "ranking_scope": "", "duplicates": 0,
               "saved": 0, "price_unverified_remaining": 0},
  "verification": {"homepage_matches_db": null, "run_status": "partial", "failure_cause": "", "improvement": ""},
  "traffic": {"visitors": 0, "unique_visitors": 0, "page_views": 0, "outbound_clicks": 0,
              "top_viewed": [], "top_liked": [], "channel_visits": {}, "ad_spend": 0, "ctr": null, "cpc": null,
              "affiliate_revenue": null, "net_after_ads": null},
  "new_recommendations": [{"name": "", "brand": "", "normal_price": null, "sale_price": null, "discount_rate": null,
                           "heart_display": null, "stock_result": "", "url": "", "reason": ""}],
  "homepage_url": "https://dailydeal.kro.kr/"
}
```

- 전일 00:00~24:00 실적과 당일 보고 시각까지 실적을 구분한다.
- 확인되지 않은 구매 건수·매출은 추정해 넣지 않는다(null).

---

## 10. 기존 시스템(21절) 실패 기능 대응표

| 기존 실패 항목 | 원인(1단계 확인) | 이번 설계 대응 | 상태 |
|---|---|---|---|
| ① 실시간 전체 상품 수집 | 내부 API·약관·robots | 무신사 자동 수집 폐기. 랭킹 203개 파싱·수동검증 입력 경로. 공식 API(쿠팡)로 후보 확장 | 🟡 공식 경로 승인 후 |
| ② 실제 구매 가능 재고 | 상세·옵션 서버 403, `__NEXT_DATA__`는 품절 구분 못 함 | 옵션창 화면 기준 수동 검증 7건(12/26) + 미확인 상태 모델 + 검수 큐 | 🟡 사람 확인 전제 |
| ③ 실시간 가격 검증 | 과거 가격 잔존 | `price_check_status`·확인 시각 불변 규칙·`price_history`·`freshness` 배지 | ✅ 설계·시드 |
| ④ 실시간 구매 인기 | 시간대별 표시 변동 | 20:30 KST 추가 수집, 임계값 설정, 0개 정직 표시 | 🟡 3단계 실행 |
| ⑤ 전체 랭킹 수집 | 접근·갱신 불안정 | 08:14 실측 203개 파싱본·`ranking_checked_at`·`ranking_rank` | ✅ 이번 시드 / 🟡 자동 갱신 |
| ⑥ 자동 갱신 실행 | 저장 실패·화면 불일치 | `collection_runs`·`run_item_diffs`·`daily_snapshots`·워크플로 예시·실패 알림 | 🟡 3단계 |
| ⑦ 방문자·광고 통계 | 집계 실패 | `/api/click` + `outbound_click_events`(UTM·기기) + `analytics_daily_summary` + UTM 생성기 | ✅ 설계 / ⚪ 배포 후 집계 |
| ⑧ 제휴 수익 자동화 | 링크·채널 분석 미완성 | `affiliate_links`·`affiliate_status`·`ad_campaigns`(CTR·CPC·순수익 생성 컬럼) | ✅ 설계 / 🟡 승인 후 |

---

## 11. 구축 일정 (2 → 3 → 4 → 5단계)

| 단계 | 기간(제안) | 내용 | 완료 기준 | 현재 |
|---|---|---|---|---|
| **2단계** 설계·프로토타입 | 2026-12-26 (완료) | `ARCHITECTURE.md`, `schema.sql`, `public/` 프로토타입·관리자 와이어프레임, `worker/`, `collect_adapters/`, 워크플로 예시, `DEPLOYMENT_AND_MIGRATION.md`, `VALIDATION.md` | 산출물 + 로컬 검증 통과 | ✅ 이번 작업 |
| **3단계** 자동 갱신 | 계정 3종 준비 후 3~5일 | Supabase 적용·시드 적재, Worker 배포, 03:00/20:30 배치(`run_daily_sync.py`: 선정·중복제거·diff·snapshot), 수동 검증 inbox, 운영 보고 생성 | 최소 3회 자동 갱신 성공, 3그룹 선정·중복 제거 동작 | ⚪ |
| **4단계** 분석·수익화 | 3~4일 | Worker `/api/click` 수집 활성화, UTM 링크로 채널 배포, 제휴 프로그램 신청·승인 후 링크 반영, 일일 보고 전달 | 방문·클릭 통계 실제 숫자 확인, 제휴 링크 승인 상태 반영 | ⚪ |
| **5단계** 운영 안정성 | 7일 연속 | 7일 연속 자동 운영, 새벽 3시 갱신·오전 8시 보고·신규 발굴·품절 제외·가격 반영·DB/화면 일치·장애 알림·백업/복구 | 7일 연속 성공 + 복구 리허설 → **운영자 승인 후** `dailydeal.kro.kr` CNAME 전환·정식 운영 | ⚪ |

---

## 12. 운영자 결정이 필요한 항목 (막힌 지점)

1. **무료 계정 3종 준비**: Cloudflare · Supabase · GitHub (현재 저장된 로그인에는 Google 계정만 있음). Google 계정으로 새로 만들거나 기존 계정을 연결해야 배포로 넘어갈 수 있다.
2. **GitHub 저장소 공개 범위**: public(무료·무제한, 비밀값 0 전제) vs private(월 $12 포함량). 권고: public.
3. **무신사 데이터·이미지 이용 경로**: ① 무신사 큐레이터 승인(가입 심사 최대 21일) 후 제휴 링크·이미지 사용 가능 범위를 공식 확인 → ② 쿠팡파트너스 Open API 승인을 병행해 공식 API 기반 소스 확보 → ③ 운영자가 직접 확인한 수동 검증 입력으로만 무신사 상품 유지. **무신사 사전 협의 없이 자동 수집·이미지 영리 사용은 하지 않는다.**
4. **`1451636` 재입고 처리**: 현재 판매중·재고 있음(26·28)이지만 "재입고" 공식 표시가 없어 `restock_review_required=true`. 게시 유지/숨김은 운영자 확인 후.
5. **구매 인기 임계값**: '보는 중 1,000명 이상' 유지 vs 저녁 수집 후 하향(예: 500명). 현재는 유지 + 20:30 수집 추가.
6. **도메인 전환 시점**: 5단계 7일 검증 완료 후 운영자 승인 시 CNAME 변경(롤백: `custom-domains.chatgpt.site`로 되돌림).

---

## 13. 관련 파일

| 파일 | 설명 |
|---|---|
| `schema.sql` | Supabase/PostgreSQL DDL (14 테이블·2 뷰·RPC 3·트리거·RLS·권한) |
| `public/index.html` · `styles.css` · `app.js` | 소비자용 단일 스크롤 프로토타입 |
| `public/admin/index.html` · `admin.js` · `admin.css` | 관리자 와이어프레임(로컬 데모) |
| `public/robots.txt` · `sitemap.xml` | SEO |
| `public/data/catalog.json` | `build_seed.py`가 만든 실제 검증 데이터 |
| `scripts/build_seed.py` | 시드 생성·교차 검증 |
| `worker/index.js` · `worker/wrangler.toml.example` | Cloudflare Worker API |
| `scripts/collect_adapters/*.py` | 어댑터 인터페이스·수동 검증 임포터·쿠팡 스텁 |
| `.github/workflows/daily-sync.yml.example` | GitHub Actions 스케줄 예시 |
| `DEPLOYMENT_AND_MIGRATION.md` | 배포·이전·롤백·백업 절차 |
| `scripts/validate_phase2.py` | 정적·구조 자동 점검(시드·DDL 파서·JS 문법·민감정보·HTML/SEO) |
| `scripts/smoke_test_dom.mjs` | jsdom DOM 스모크 테스트(공개·관리자 화면 동작) |
| `VALIDATION.md` | 실제 검증 결과와 미검증 항목 (`VALIDATION_static.log`·`VALIDATION_smoke.log` 원문) |
