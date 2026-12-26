# 🚀 오늘의 득템 2단계 → 3단계 배포·이전·롤백 안내

> 이 문서의 절차는 **아직 실행하지 않았습니다**(가입·배포·DB 생성·CNAME 변경 금지). 2단계 프로토타입 검토 후 운영자 승인을 받고 3단계에서 진행합니다.
> 모든 계정과 권한은 운영자 본인 명의로 만들고, 운영자가 직접 관리합니다.

---

## 1. 사전 준비 체크리스트

| 항목 | 준비물 | 현재 상태 | 비고 |
|---|---|---|---|
| Cloudflare 계정 | 이메일 인증 | ❌ 미확인(저장된 로그인 없음) | Pages + Workers + DNS |
| Supabase 계정 | 이메일 인증 | ❌ 미확인 | 프로젝트 1개(Free 2개까지) |
| GitHub 계정 | 이메일 인증 | ❌ 미확인 | Actions + 저장소 |
| 운영자 이메일 수신 | 보고 수신 | ⚪ | 20절 자동 보고용 |
| 도메인 관리 | `dailydeal.kro.kr` DNS 수정 권한(내도메인.한국) | 🟡 현재 CNAME → `custom-domains.chatgpt.site` | 전환은 마지막 단계, 운영자 승인 후 |
| 결제수단 | 유료 전환 시에만 필요 | — | 무료 한도 내에서는 불필요 |

권장: 3개 서비스 모두 **운영자 본인 Google 계정**으로 가입하면 관리가 단순하다. 비밀번호는 Pickle/vault에 저장(코드·문서에 값 기재 금지).

---

## 2. Supabase 프로젝트 만들기 + 스키마 적용

1. Supabase 대시보드 → **New project** → Organization/이름(예: `dailydeal`), 리전은 `Northeast Asia (Seoul)` 권장, DB 비밀번호는 vault에 보관.
2. **SQL Editor** → `schema.sql` 전체를 붙여넣고 Run. (실패 시 메시지의 줄을 확인해 수정)
3. 확인 쿼리:
   ```sql
   select table_name from information_schema.tables where table_schema = 'public' order by 1;
   select count(*) from pg_policies where schemaname = 'public';       -- RLS 정책 수
   select * from public.v_public_catalog limit 5;                       -- 아직 0건(시드 전)
   ```
   - 테이블 14개(`products`, `product_variants`, `price_history`, `collection_runs`, `run_item_diffs`, `daily_snapshots`, `blocked_products`, `affiliate_links`, `site_settings`, `product_likes`, `outbound_click_events`, `ad_campaigns`, `analytics_daily_summary`, `admin_audit_logs`), 뷰 2개(`v_public_catalog`, `v_public_settings`).
4. **관리자 계정**: Authentication → Users → Add user(운영자 이메일) → User metadata(App metadata)에 `{"role":"admin"}` 지정. (일반 가입자에게는 절대 부여하지 않음)
5. **키 확인**: Project Settings → API — `Project URL`, `anon public` 키는 공개 클라이언트/Worker 환경 변수용, `service_role` 키는 GitHub Secrets/서버에만. **어느 키도 파일에 적지 않는다.**
6. **시드 적재(3단계)**: `public/data/catalog.json`의 52개 상품을 `products`·`product_variants`·`price_history`·`daily_snapshots`에 적재하는 스크립트(`scripts/run_daily_sync.py`, 3단계 구현)를 실행하거나, 수동 검증 임포터 출력 SQL을 SQL Editor에서 실행.
7. **site_settings 공개 항목**: `public.affiliate_disclosure`, `public.banner`, `public.image_display_mode` 등 `is_public=true`로 넣는다.

---

## 3. GitHub 저장소

1. 새 저장소 생성(예: `dailydeal`) — **public 권장**(Actions 무료·무제한, 비밀값 0 전제) 또는 private(월 $12 포함량).
2. 올릴 것: ``의 `public/`, `worker/`, `scripts/`, `.github/workflows/daily-sync.yml.example`(복사 → `.github/workflows/daily-sync.yml`), 문서.
3. **올리지 말 것**: `data-inbox/`(운영자 검수 원문), `out/`, 백업 JSON/CSV, `.env`, `wrangler.toml`의 실제 값.
4. 저장소 Settings → Secrets and variables → Actions 에 시크릿 등록(이름만):
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, (선택) `ALERT_WEBHOOK_URL`, `CLOUDFLARE_DEPLOY_HOOK_URL`.
5. Actions 탭에서 `dailydeal-daily-sync` → **Run workflow**로 수동 1회 실행해 권한·경로 확인.

---

## 4. Cloudflare Pages (정적 사이트)

1. Cloudflare 대시보드 → Workers & Pages → **Create → Pages → Connect to Git** → 저장소 선택.
2. 빌드 설정:
   - Framework preset: **None**
   - Build command: *(비움)*
   - Build output directory: `public`
   - 루트 디렉터리: 저장소 루트
3. 배포 후 `https://<project>.pages.dev`에서 `index.html`·`admin/index.html` 접속 확인.
4. **커스텀 도메인은 아직 연결하지 않는다** — 5단계 검증·운영자 승인 후(7절).
5. (선택) `public/app.js` 상단 주석처럼 배포 페이지에서 API 주소를 쓰려면 `index.html`에 다음 한 줄을 추가하거나 Pages Function으로 `/api/*`를 Worker에 프록시한다:
   `<script>window.DAILYDEAL_API_BASE = 'https://<worker-subdomain>.workers.dev';</script>`
   비어 있으면 사이트는 localStorage 전용 찜으로 동작한다.

---

## 5. Cloudflare Workers (API)

1. `worker/wrangler.toml.example` → `worker/wrangler.toml`로 복사하고 `name`·`compatibility_date`만 조정.
2. 시크릿 등록(값은 대시보드에서 직접 입력):
   `npx wrangler secret put SUPABASE_URL`, `SUPABASE_ANON_KEY`, `LIKE_HASH_SALT`
3. 배포: `cd worker && npx wrangler deploy`
4. 확인:
   - `GET https://<worker>/api/health` → `{"ok":true,"configured":true,...}`
   - `GET https://<worker>/api/catalog` → `v_public_catalog` 행(시드 적재 후)
   - `POST /api/like` 는 16자 이상의 `X-Device-Token` 헤더 필요(없으면 400)
5. CORS: `wrangler.toml`의 `ALLOWED_ORIGIN`에 `https://dailydeal.kro.kr,https://<project>.pages.dev`를 쉼표로.
6. Cloudflare 대시보드 → Security → **Rate limiting 규칙** 권장: `/api/like` 10req/분/기기(IP 기준 가능 범위), `/api/click` 60req/분. (KV를 레이트리밋에 쓰면 Free 쓰기 한도 1,000/일 주의)

---

## 6. 3회 / 7일 안정성 테스트 (작업지시서 24절 3·5단계)

### 3회 자동 갱신 테스트 (3단계 진입)
- [ ] 1회차: `workflow_dispatch` → `collection_runs` 1행, status(!=failed), `run_item_diffs` 기록, `daily_snapshots` 저장, 공개 화면과 DB 개수 일치.
- [ ] 2회차: 기존 유지(`kept`) 상품이 다수, 가격 변경이 있으면 `price_down`/`price_up` 기록, 미확인은 `stock_unverified`/`price_unverified`.
- [ ] 3회차: 중복 제거(그룹 간 ID 중복 0), `unverified_stock_count` 별도 기록, 20:30 KST 실행에서 구매 인기 후보 수 확인(저녁 기준 `viewers_now ≥ 1000` 후보가 몇 개인지 기록).

### 7일 연속 운영 테스트 (5단계)
| 일차 | 확인 항목 | 기록 위치 |
|---|---|---|
| 1~7 | 03:00 KST 갱신 성공/실패·원인 | `collection_runs.status`, `error_summary` |
| 1~7 | 08:00 KST 운영 보고 도착 | 메일/알림 + `collection_runs.report` |
| 매일 | 신규 상품 발굴 수 | `new_count` |
| 매일 | 명시적 품절 자동 제외 | `sold_out_hidden` + `v_public_catalog` 미포함 |
| 매일 | 가격 변경 반영 | `price_down`/`price_up`/`price_history` |
| 매일 | 사이즈별 재고 검증 수 / 미확인 수 | `stock_verified_count`/`unverified_stock_count` |
| 매일 | 홈페이지 표시 = DB 공개 뷰 | `select count(*) from v_public_catalog` vs 화면 카드 수 |
| - | 장애 시 알림 | GitHub 이슈/웹훅 수신 |
| - | 백업/복구 리허설 1회 | 10절 |
| 7일 후 | 결과 보고 → 운영자 승인 → 정식 전환 | 이 문서 7절 |

---

## 7. `dailydeal.kro.kr` 전환 (운영자 승인 필수)

**현재 상태(1단계 확인)**: `dailydeal.kro.kr` CNAME → `custom-domains.chatgpt.site` → ChatGPT Sites 앱. 기존 사이트는 이번 작업에서 **건드리지 않았다.**

**전환 순서**
1. 5단계 7일 검증 결과를 운영자에게 보고하고 **명시적 승인**을 받는다.
2. Cloudflare Pages → Custom domains → **Set up a custom domain** → `dailydeal.kro.kr` 입력. Cloudflare가 표시하는 CNAME 대상(`<project>.pages.dev`)을 확인.
3. 내도메인.한국에서 `dailydeal.kro.kr`의 CNAME 값을 기존 `custom-domains.chatgpt.site` → Cloudflare Pages 대상으로 변경.
4. 전파 확인: `dig +short dailydeal.kro.kr CNAME` / `curl -I https://dailydeal.kro.kr/` → 200, 인증서 정상(Cloudflare 자동 SSL).
5. 확인: 모바일·PC 접속, `robots.txt`·`sitemap.xml` 200, `/share/<id>` OG 동작, `/api/health` 200.
6. 검색엔진: 네이버 서치어드바이저·Google Search Console에 `sitemap.xml` 제출(소유확인 필요 시 운영자 계정).

**즉시 롤백(3분)**
- 내도메인.한국에서 CNAME을 `custom-domains.chatgpt.site`로 되돌린다 → 기존 ChatGPT Sites 사이트로 복귀(기존 사이트는 종료하지 않았으므로 그대로 동작).
- Pages 커스텀 도메인은 제거하거나 유지(영향 없음). TTL 반영까지 수 분 소요.
- 롤백 판단 기준: 첫 24시간 내 오류율·접속 불가·데이터 불일치 등 중대 문제.

**기존 사이트 종료는 별도 운영자 승인 후에만** (작업지시서 23절).

---

## 8. 백업·복구

| 방법 | 주기 | 보관 위치 | 비고 |
|---|---|---|---|
| Supabase `pg_dump` (GitHub Actions 또는 로컬) | 주 1회(일요일) | 운영자 비공개 저장소/로컬 (공개 저장소 금지) | Free 플랜은 자동 백업 없음 |
| 관리자 화면 JSON/CSV 내보내기 | 변경 후 수시 | 운영자 로컬 | `public/admin` 백업 탭 |
| `public/data/catalog.json` | 생성할 때마다 | 저장소 | 공개 가능한 값만(비밀값 없음) |
| `site_settings` JSON | 변경 후 | 비공개 보관 | 설정 복구용 |

**복구 순서**: 새 Supabase 프로젝트 → `schema.sql` 실행 → 백업 dump 복원(`psql -f backup.sql`) 또는 수동 검증 임포터/시드로 재적재 → `v_public_catalog` 건수 확인 → Worker 환경 변수 재설정 → 헬스체크.

**백업 리허설(5단계)**: 별도 테스트 프로젝트에 dump 복원 → 공개 뷰 건수·최신 확인 시각 일치 확인.

---

## 9. 다른 서버로 이전하는 방법 (종속 방지)

- 데이터: 표준 PostgreSQL dump + `public/data/catalog.json`(JSON) — 어느 호스팅에서도 복원 가능.
- 프론트: 정적 HTML/CSS/JS — Netlify·GitHub Pages·S3 등에 그대로 배포 가능(단, Vercel Hobby는 비상업 약관으로 제외).
- API: `worker/index.js`는 표준 Fetch API 핸들러 1개 파일 → Cloudflare Workers·Pages Functions·Deno Deploy 등으로 이식 가능.
- 도메인: kro.kr CNAME은 어느 대상으로든 변경 가능(또는 유료 도메인으로 이전).

---

## 10. 운영 비용 체크리스트

| 항목 | 지금 | 확인 시점 |
|---|---|---|
| Cloudflare Pages·Workers Free | 0원 | Workers 요청 대시보드 주 1회 확인(일 10만 한도) |
| Supabase Free | 0원 | DB 사용량·egress 월 1회, 프로젝트 정지 메일 주의(keepalive로 예방) |
| GitHub Actions | 0원(public) | private 전환 시 월 사용 분 확인($12 포함량) |
| 도메인 kro.kr | 0원 | 만료·연장 주기 확인(⚪) |
| 제휴 프로그램 | 무료 가입 | 수수료율·정산·한도는 승인 후 공식 문서 재확인 |
| 광고비 | 0원(미집행) | **집행 전 운영자 승인**. `ad_campaigns`에 실제 숫자만 |
| 유료 전환 임계치 | — | Workers 일 10만 회 초과 시 $5/월 · Supabase Pro $25/월(정지 면제·백업) |

---

## 11. 장애 대응 빠른 참조

| 증상 | 확인 | 조치 |
|---|---|---|
| 상품 데이터 안 보임 | `/api/health`·`/api/catalog` 상태, Pages 배포 로그 | `configured:false`면 Worker 시크릿 확인. Workers 1027이면 요청 한도 초과 → 캐시 TTL 연장/유료 검토 |
| "부분 갱신(partial)" 배너 지속 | `collection_runs` 최신 행의 `error_summary` | 수동 검증 입력 보완 후 `workflow_dispatch` 재실행 |
| 2일 이상 갱신 안 됨(stale) | GitHub Actions 실행 기록·이슈 알림 | Actions 재실행. 실패 원인이 무신사 접근 차단이면 자동 수집을 시도하지 말고 수동 검증으로 전환 |
| 찜이 안 됨 | `window.DAILYDEAL_API_BASE` 설정, `/api/like` 응답 | 미설정 시 localStorage 전용(정상). 429면 레이트리밋 |
| 사이트 오류 | 즉시 7절 롤백 | CNAME을 `custom-domains.chatgpt.site`로 되돌림 |
| Supabase 프로젝트 정지 | 이메일 경고·대시보드 | 1년 내 복원 가능. 복원 후 keepalive 확인 |
