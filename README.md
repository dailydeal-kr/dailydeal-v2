# 오늘의 득템 (Daily Deal)

매일 무신사 아울렛·기획전 상품 중 가격 경쟁력과 인기도를 확인한 상품을 골라 보여 주는 정적 웹사이트입니다.
재고·가격 데이터는 사람이 직접 확인한 값만 사용하며, 자동 크롤링·우회 코드는 포함하지 않습니다.

## 구성

| 경로 | 설명 |
|---|---|
| `public/` | 정적 프론트엔드 (Cloudflare Pages 등에 그대로 배포 가능) |
| `public/data/catalog.json` | 현재 공개 중인 상품 데이터 (비밀값 없음) |
| `public/admin/` | 운영자용 관리 화면 (정적 프로토타입) |
| `worker/` | Cloudflare Worker API 핸들러 (`index.js`)와 설정 예시 |
| `scripts/` | 시드/검증/수동 검증 임포터 스크립트 |
| `schema.sql` | Supabase(PostgreSQL) 스키마·RLS·뷰 |
| `.github/workflows/daily-sync.yml` | 매일 갱신·keepalive·실패 알림 GitHub Actions |
| `ARCHITECTURE.md` | 전체 구조 설계 |
| `DEPLOYMENT_AND_MIGRATION.md` | 배포·이전·롤백 절차 |
| `VALIDATION.md` | 2단계 프로토타입 검증 기록 |

## 로컬 확인

```bash
python3 -m http.server 8787 --directory public
# 브라우저에서 http://localhost:8787/ 접속
```

## 배포 메모 (무료 티어)

- **Cloudflare Pages**: Framework preset `None`, 빌드 명령 없음, 출력 디렉터리 `public`
- **Cloudflare Workers**: `worker/wrangler.toml.example`을 복사해 사용하고 시크릿은 `wrangler secret put`으로만 등록
- **Supabase**: 새 프로젝트의 SQL Editor에서 `schema.sql` 실행 (리전: Northeast Asia (Seoul) 권장)

비밀값(키·토큰·비밀번호)은 저장소에 넣지 않습니다. `.env`, `wrangler.toml`, `data-inbox/`, `out/`은 `.gitignore`로 제외됩니다.
