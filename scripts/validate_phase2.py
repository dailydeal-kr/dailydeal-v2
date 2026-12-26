#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
오늘의 득템 2단계 — 산출물 자동 점검 스크립트

검사 항목
  A. public/data/catalog.json — 그룹/상태 건수, 실제 원본과의 일치, 허구 값·중복 없음
  B. schema.sql — PostgreSQL 파서(pglast) 문법 검사 + 필수 테이블/컬럼/RLS 확인
  C. JavaScript — node --check (app.js, admin.js, worker/index.js)
  D. 민감 정보 스캔 — 실명·이메일·전화번호·토큰 패턴이 산출물에 없는지
  E. HTML·SEO — 로컬 자산 경로 존재, og/twitter/canonical, robots/sitemap

사용:
  python3 scripts/validate_phase2.py            # 전체(노드는 NODE_BIN 또는 PATH)
  NODE_BIN=/path/to/node python3 scripts/validate_phase2.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
PHASE2 = HERE.parents[1]
WS = HERE.parents[3]

CATALOG = PHASE2 / "public/data/catalog.json"
SCHEMA = PHASE2 / "schema.sql"
PUBLIC = PHASE2 / "public"
RANK_JSON = WS / "work/dailydeal-v2-phase1/raw/rank_199_000_all_parsed.json"
CAND_JSON = WS / "downloads/highprice-winter/candidates.json"
SHOTS = WS / "work/dailydeal-v2-phase1/screenshots"

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, bool(ok), detail))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


# ---------------------------------------------------------------------------
# A. catalog.json
# ---------------------------------------------------------------------------
def validate_catalog() -> None:
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    items = cat["items"]
    by_id = {it["id"]: it for it in items}
    groups = cat["groups"]
    meta = cat["meta"]
    counts = meta["counts"]

    check("catalog.items 52개 게시", len(items) == 52 and counts["published_total"] == 52, f"{len(items)}개")
    check("그룹 건수 ultra 30 / popular 0 / ranking 20 / conditional 2",
          (groups["ultra_deal"]["count"], groups["purchase_popular"]["count"],
           groups["ranking_under_50k"]["count"], groups["conditional"]["count"]) == (30, 0, 20, 2),
          f"{[groups[k]['count'] for k in ('ultra_deal','purchase_popular','ranking_under_50k','conditional')]}")
    check("그룹 item_ids 합 == items 수, 중복 ID 0",
          sum(len(groups[k]["item_ids"]) for k in groups) == len(items)
          and len(set(it["id"] for it in items)) == len(items)
          and all(i in by_id for k in groups for i in groups[k]["item_ids"]))
    check("구매 인기 상품 0개(08:14 실측) · 빈 상태 안내 존재",
          groups["purchase_popular"]["item_ids"] == [] and "0개" in groups["purchase_popular"]["empty_message"]
          and groups["purchase_popular"]["measured"]["viewers_ge_1000"] == 0)

    dist = Counter((it["groups"][0], it["stock_check_status"], it["price_check_status"], it["freshness"]) for it in items)
    detail = "; ".join(f"{k[0]}/{k[1]}/{k[2]}/{k[3]}={v}" for k, v in sorted(dist.items()))
    check("상태 분포: 재고 검증 30(당일 7·전일 23) + 미확인 22",
          sum(v for k, v in dist.items() if k[1].startswith("verified")) == 30
          and sum(v for k, v in dist.items() if k[1].startswith("unverified")) == 22
          and sum(v for k, v in dist.items() if k[3] == "today" and k[0] == "ultra_deal") == 7
          and counts["unverified_stock"] == 22, detail)

    ranking_map = {str(r["id"]): r for r in json.loads(RANK_JSON.read_text(encoding="utf-8"))}
    cand = json.loads(CAND_JSON.read_text(encoding="utf-8"))
    cand_map = {str(c["id"]): c for c in cand["items"]}
    rank_items = [by_id[i] for i in groups["ranking_under_50k"]["item_ids"]]
    ok_rank = all(it["sale_price"] <= 50000 and it["stock_check_status"] == "unverified_pending"
                  and it["price_check_status"] == "verified" and it["ranking_rank"] == ranking_map[it["goods_no"]]["rank"]
                  and it["sale_price"] == ranking_map[it["goods_no"]]["price"] for it in rank_items)
    check("랭킹 20개: 5만원 이하·가격 검증·재고 unverified_pending·실제 순위/가격 일치", ok_rank,
          "ranks " + ",".join(str(it["ranking_rank"]) for it in rank_items))
    check("랭킹 20개 모두 1,000명 이상 보는 중 0명(전원 <1000)",
          all((it["views_now"] or 0) < 1000 for it in rank_items))

    cond = [by_id[i] for i in groups["conditional"]["item_ids"]]
    check("조건부 2개(7861581·7861580): conditional_only·조건부가 990·일반가 15,900·초특가와 분리",
          sorted(it["goods_no"] for it in cond) == ["7861580", "7861581"]
          and all(it["price_check_status"] == "conditional_only" and it["conditional_price"] == 990
                  and it["sale_price"] == 15900 and it["discount_rate"] is None
                  and "ultra_deal" not in it["groups"] and it["stock_check_status"] == "unverified_pending" for it in cond))
    check("조건부 이벤트 기간/조건 기록(12-03~12-31, 조기종료)", cat["settings"]["conditional_event"]["period_end"] == "2026-12-31"
          and len(cat["settings"]["conditional_event"]["terms"]) >= 6)

    today = [it for it in items if it["groups"][0] == "ultra_deal" and it["freshness"] == "today"]
    expected_today = {"2670700": "08:39", "4446080": "08:53", "2653653": "08:43", "5568780": "08:44",
                      "2098793": "08:44", "1643829": "08:43", "1451636": "08:47"}
    ok_today = len(today) == 7 and all(
        it["goods_no"] in expected_today and it["last_stock_verified_at"][11:16] == expected_today[it["goods_no"]]
        and it["last_price_verified_at"] == it["last_stock_verified_at"]
        and it["evidence_screenshot"] and (WS / it["evidence_screenshot"]).exists()
        for it in today)
    check("당일 옵션창 검증 7개: 정확한 확인 시각(08:39~08:53)·스크린샷 파일 존재·verified 상태", ok_today,
          ", ".join(f"{it['goods_no']}@{it['last_stock_verified_at'][11:16]}" for it in today))
    check("당일 7개 상태: 5568780 verified_available, 나머지 6 verified_limited",
          sorted((it["goods_no"], it["stock_check_status"]) for it in today) ==
          sorted([("5568780", "verified_available"), ("2670700", "verified_limited"), ("4446080", "verified_limited"),
                  ("2653653", "verified_limited"), ("2098793", "verified_limited"), ("1643829", "verified_limited"),
                  ("1451636", "verified_limited")]))

    prev = [it for it in items if it["freshness"] == "previous_day"]
    check("전일(12-25) 확인 23개: 후보 28 - 당일 재검증 5, 확인 시각 2026-12-25 표기",
          len(prev) == 23 and all(it["last_stock_verified_at"] == "2026-12-25" and it["goods_no"] in cand_map for it in prev))

    p145 = by_id.get("musinsa-1451636")
    check("1451636 재입고 확인 규칙: is_restock_confirmed=false · restock_review_required=true",
          bool(p145) and p145["is_restock_confirmed"] is False and p145["restock_review_required"] is True)

    check("모든 게시 상품: 가격·확인 시각 정합성(verified는 확인 시각 필수, 미확인 상태엔 확인 시각 없음)",
          all((it["price_check_status"] != "verified" or it["last_price_verified_at"])
              and (not it["stock_check_status"].startswith("unverified") or it["last_stock_verified_at"] is None)
              and (not it["price_check_status"].startswith("unverified") or it["last_price_verified_at"] is None)
              for it in items))
    check("제외(미확인 차단) 3건 기록", len(cat["selection_audit"]["excluded_unverified"]) == 3
          and all(e["exclude_reason"] == "unverified_blocked" for e in cat["selection_audit"]["excluded_unverified"]))
    check("랭킹 건너뛴 비상품(무신사머니 상품권) 2건 기록", len(cat["selection_audit"]["ranking_under_50k"]["skipped_non_product"]) == 2)
    bad = [it["id"] for it in items if re.search(r"sample|테스트|가짜|fake|dummy", json.dumps(it, ensure_ascii=False), re.I)]
    check("샘플/가짜 표기 상품 0건", not bad, str(bad[:3]))
    check("모든 상품 groups 1개·is_visible·source_url 존재",
          all(len(it["groups"]) == 1 and it["is_visible"] and it["source_url"] for it in items))
    check("메타 run_status=partial · 사유·미확인 수 기록",
          meta["run_status"] == "partial" and bool(meta["run_status_reason"]) and meta["unverified_stock_count"] == 22)
    check("이미지 라이선스 상태: 52개 모두 승인 전(permission_required/unverified), approved 0",
          all(it["image_license_status"] in ("permission_required", "unverified") for it in items))
    aff = [it for it in items if it["affiliate_status"] != "none" or it["affiliate_url"]]
    check("제휴 링크 승인 전 미적용(모든 상품 affiliate_status=none, affiliate_url=null)", not aff and meta["affiliate_active"] is False)


# ---------------------------------------------------------------------------
# B. schema.sql
# ---------------------------------------------------------------------------
REQUIRED_TABLES = ["products", "product_variants", "price_history", "collection_runs", "run_item_diffs",
                   "daily_snapshots", "blocked_products", "affiliate_links", "site_settings", "product_likes",
                   "outbound_click_events", "ad_campaigns", "analytics_daily_summary", "admin_audit_logs"]
REQUIRED_PRODUCT_COLS = ["source_type", "external_id", "brand", "name", "model_name", "sku", "gender", "category",
                         "normal_price", "sale_price", "conditional_price", "discount_rate", "discount_condition",
                         "image_license_status", "affiliate_status", "musinsa_heart_count", "self_like_count",
                         "price_check_status", "stock_check_status", "largest_size_only", "is_restock_confirmed",
                         "last_price_verified_at", "last_stock_verified_at", "first_listed_at", "last_seen_at",
                         "relisted_at", "exclude_reason", "groups", "is_visible", "data_source", "raw_source_note"]


def validate_schema() -> None:
    sql = SCHEMA.read_text(encoding="utf-8")
    parsed = False
    n_stmts = 0
    try:
        import pglast  # type: ignore
        stmts = pglast.parse_sql(sql)
        n_stmts = len(stmts)
        parsed = True
        kinds = Counter(type(s.stmt).__name__ for s in stmts)
        check("schema.sql PostgreSQL 파서(pglast) 구문 검사", True,
              f"{n_stmts} statements · " + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
    except ImportError:
        check("schema.sql PostgreSQL 파서(pglast) 구문 검사", False, "pglast 미설치 — 대체 검사로 진행")
    except Exception as e:  # noqa: BLE001
        check("schema.sql PostgreSQL 파서(pglast) 구문 검사", False, f"구문 오류: {e}")
        return

    for t in REQUIRED_TABLES:
        check(f"테이블 {t} + RLS 활성", bool(re.search(rf"create table if not exists public\.{t}\b", sql))
              and bool(re.search(rf"alter table public\.{t}\s+enable row level security", sql)))
    prod_block = re.search(r"create table if not exists public\.products \((.*?)\n\);", sql, re.S).group(1)
    missing = [c for c in REQUIRED_PRODUCT_COLS if not re.search(rf"\b{re.escape(c)}\b", prod_block)]
    check("products 필수 컬럼 존재", not missing, "누락: " + ", ".join(missing) if missing else f"{len(REQUIRED_PRODUCT_COLS)}개 확인")
    check("products (source_type, external_id) UNIQUE", "unique (source_type, external_id)" in prod_block)
    check("stock_check_status 7개 값 체크 제약", all(v in sql for v in [
        "verified_available", "verified_limited", "verified_sold_out", "verified_largest_only",
        "unverified_blocked", "unverified_error", "unverified_pending"]))
    check("price_check_status 4개 값 체크 제약", all(v in sql for v in [
        "'verified'", "'unverified_error'", "'unverified_blocked'", "'conditional_only'"]))
    check("run_item_diffs 10개 diff_type", all(f"'{v}'" in sql for v in [
        "new", "kept", "price_down", "price_up", "sold_out_hidden", "ended_hidden",
        "criteria_removed", "restocked", "price_unverified", "stock_unverified"]))
    check("뷰 v_public_catalog / v_public_settings", "create or replace view public.v_public_catalog" in sql
          and "create or replace view public.v_public_settings" in sql and "is_stock_unverified" in sql)
    check("RPC 3종(api_toggle_like·api_my_likes·api_record_click) + 권한 회수/부여", all(
        f"function public.{f}" in sql for f in ("api_toggle_like", "api_my_likes", "api_record_click"))
        and sql.count("revoke all on function") == 3 and sql.count("grant execute on function") >= 3)
    check("트리거(updated_at·찜 수 동기화·금지 상품 반영)", all(
        x in sql for x in ("trg_products_updated_at", "trg_product_likes_sync", "trg_blocked_products_apply")))
    check("is_admin() app_metadata.role 검사", "auth.jwt() -> 'app_metadata' ->> 'role'" in sql)
    check("IP 원문 컬럼 없음(outbound_click_events)", "ip_address" not in sql and "client_ip" not in sql)
    check("괄호 균형", sql.count("(") == sql.count(")"))
    check("문장 종료 세미콜론 수", sql.count(";") >= 100, f"{sql.count(';')}개")


# ---------------------------------------------------------------------------
# C. JS 문법
# ---------------------------------------------------------------------------
def validate_js() -> None:
    node = os.environ.get("NODE_BIN") or shutil.which("node")
    files = [PUBLIC / "app.js", PUBLIC / "admin/admin.js", PHASE2 / "worker/index.js"]
    if not node:
        for f in files:
            check(f"node --check {f.relative_to(PHASE2)}", False, "node 실행 파일을 찾을 수 없음")
        return
    ver = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"       node: {ver}")
    for f in files:
        target = f
        if f.name == "index.js":  # ESM export 구문은 .mjs 로 복사해 검사
            tmp = Path(tempfile.gettempdir()) / "dailydeal_worker_check.mjs"
            tmp.write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            target = tmp
        r = subprocess.run([node, "--check", str(target)], capture_output=True, text=True)
        check(f"node --check {f.relative_to(PHASE2)}", r.returncode == 0, (r.stderr or "문법 오류 0").strip()[:200])


# ---------------------------------------------------------------------------
# D. 민감 정보
# ---------------------------------------------------------------------------
def validate_sensitive() -> None:
    patterns = {
        "이메일": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        "휴대폰 번호": re.compile(r"(?<!\d)01[0-9][-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)"),
        "주민등록번호 형태": re.compile(r"\b\d{6}[-\s]?[1-4]\d{6}\b"),
        "JWT(eyJ…)": re.compile(r"eyJ[A-Za-z0-9_-]{10,}"),
        # 실명·핸들 패턴은 이 파일에 원문이 남지 않도록 조각을 이어 붙인다(자기 검사 오탐 방지).
        "실명/핸들": re.compile("\uc774" + "\uc815\uac74" + "|" + "leejeong" + "geon" + "|" + "win" + "jungg"),
    }
    scan_roots = [PUBLIC, PHASE2 / "worker", PHASE2 / "scripts"]
    hits = []
    for root in scan_roots:
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix in (".pyc",):
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            for label, rx in patterns.items():
                for m in rx.finditer(text):
                    hits.append(f"{p.relative_to(PHASE2)} [{label}] {m.group(0)[:40]}")
    check("public·worker·scripts 민감 정보(이메일·전화·주민번호·JWT·실명) 0건", not hits, "; ".join(hits[:5]))

    docs = [PHASE2 / "ARCHITECTURE.md", PHASE2 / "DEPLOYMENT_AND_MIGRATION.md", PHASE2 / "VALIDATION.md"]
    doc_hits = []
    for p in docs:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        for label, rx in (("이메일", patterns["이메일"]), ("휴대폰 번호", patterns["휴대폰 번호"]),
                          ("JWT(eyJ…)", patterns["JWT(eyJ…)"]), ("실명/핸들", patterns["실명/핸들"])):
            for m in rx.finditer(text):
                doc_hits.append(f"{p.name} [{label}] {m.group(0)[:40]}")
    check("문서(ARCHITECTURE·DEPLOYMENT·VALIDATION) 민감 정보 0건", not doc_hits, "; ".join(doc_hits[:5]))

    pub_html = "\n".join((PUBLIC / n).read_text(encoding="utf-8") for n in ("index.html", "admin/index.html"))
    check("public HTML 에 실제 비밀값 패턴 없음(Bearer/sk-/service_role 값/SUPABASE_URL 값)",
          not re.search(r"Bearer\s+[A-Za-z0-9._-]{10,}|sk-[A-Za-z0-9]{10,}|service_role\s*[:=]\s*['\"]?[A-Za-z0-9]", pub_html))
    check("public 코드에 Supabase 실제 키 하드코딩 없음", not re.search(r"supabase\.co[\"'/]?[^\s\"']*key=", pub_html, re.I))


# ---------------------------------------------------------------------------
# E. HTML·SEO
# ---------------------------------------------------------------------------
def validate_html() -> None:
    idx = (PUBLIC / "index.html").read_text(encoding="utf-8")
    adm = (PUBLIC / "admin/index.html").read_text(encoding="utf-8")
    for label, html, base in (("index.html", idx, PUBLIC), ("admin/index.html", adm, PUBLIC / "admin")):
        refs = re.findall(r'(?:href|src)="([^"]+)"', html)
        local = [r for r in refs if not r.startswith(("http", "#", "mailto:", "data:"))]
        missing = [r for r in local if not (base / r).exists()]
        check(f"{label} 로컬 자산 경로 존재", not missing,
              f"{len(local)}개 확인" if not missing else "누락: " + ", ".join(sorted(set(missing))))
    check("index.html SEO: canonical https://dailydeal.kro.kr/ · og:* · twitter:*",
          'rel="canonical" href="https://dailydeal.kro.kr/"' in idx
          and all(t in idx for t in ('property="og:title"', 'property="og:description"', 'property="og:url"',
                                     'name="twitter:card"', 'name="twitter:title"', 'og:site_name')))
    check("index.html 필수 UI: 로고·태그라인·3그룹·조건부·필터·모달·제휴 안내",
          all(t in idx for t in ("오늘의 득템", "매일 발견하는 브랜드 초특가", "초특가 상품", "구매 인기 상품",
                                 "5만원 이하 무신사 인기 랭킹", "조건부 할인", 'id="filter-toggle"', "dialog-terms",
                                 "dialog-privacy", 'id="affiliate-disclosure"')))
    check("index.html 필터 옵션: 가격 6단계·할인 3단계·정렬 9종·상태 4종·성별·카테고리·사이즈",
          all(t in idx for t in ('value="5000"', 'value="10000"', 'value="15000"', 'value="20000"', 'value="30000"',
                                 'value="50000"', 'value="70"', 'value="80"', 'value="90"', 'value="recommended"',
                                 'value="price_asc"', 'value="discount_desc"', 'value="heart_desc"', 'value="rating_desc"',
                                 'value="review_desc"', 'value="new_desc"', 'value="interest_desc"', 'value="ranking_asc"',
                                 'value="purchasable"', 'value="unverified"', 'value="new"', 'value="liked"',
                                 'value="men"', 'value="women"', 'value="unisex"', 'value="clothing"', 'value="shoes"',
                                 'value="bag"', 'value="accessories"', 'id="f-size"')))
    css = (PUBLIC / "styles.css").read_text(encoding="utf-8")
    check("styles.css 반응형 4열/3열/2열 그리드 정의",
          "repeat(4, minmax(0, 1fr))" in css and "repeat(3, minmax(0, 1fr))" in css and "repeat(2, minmax(0, 1fr))" in css
          and "@media (max-width: 860px)" in css)
    admin_css = (PUBLIC / "admin/admin.css").read_text(encoding="utf-8")
    check("admin 와이어프레임: 데모 표시·비활성 로그인 슬롯·11개 탭",
          "로컬 와이어프레임" in adm and 'id="auth-form"' in adm.replace('class="auth-form" id="auth-form"', 'id="auth-form"')
          and adm.count('data-tab="') == 11 and 'type="text" id="auth-id"' in adm and "disabled" in adm)
    adm_js = (PUBLIC / "admin/admin.js").read_text(encoding="utf-8")
    check("admin.js 기능: 백업 내보내기(JSON/CSV)·UTM 생성·금지 ID·제휴 링크·미확인 검수·설정",
          all(t in adm_js for t in ("exportJson", "exportCsv", "buildUtmUrl", "blocked-form", "affiliate-table",
                                    "review-table", "settings-form", "renderStats", "renderHistory", "renderCampaigns"))
          and "password" not in adm_js.lower())
    app_js = (PUBLIC / "app.js").read_text(encoding="utf-8")
    check("app.js 기능: 찜 localStorage·Worker 어댑터·9종 정렬·미확인/조건부 배지·대체 SVG·모달",
          all(t in app_js for t in ("localStorage", "/api/like", "/api/click", "price_asc", "discount_desc", "heart_desc",
                                    "rating_desc", "review_desc", "new_desc", "interest_desc", "ranking_asc",
                                    "재고 미확인", "조건부 할인", "placeholderSvg", "showModal", "purchase_interest")))
    check("app.js 금지 표현(전환율·판매량 단정) 없음 — '전환율'은 부정 문맥에만",
          all("전환율" not in line or ("아님" in line or "아니" in line or "금지" in line)
              for line in app_js.splitlines() if "전환율" in line))
    robots = (PUBLIC / "robots.txt").read_text(encoding="utf-8")
    sm = (PUBLIC / "sitemap.xml").read_text(encoding="utf-8")
    check("robots.txt: Allow / · Disallow /admin/ · Sitemap URL", "Allow: /" in robots and "Disallow: /admin/" in robots
          and "Sitemap: https://dailydeal.kro.kr/sitemap.xml" in robots)
    check("sitemap.xml: 홈 URL·lastmod 2026-12-26", "<loc>https://dailydeal.kro.kr/</loc>" in sm and "<lastmod>2026-12-26</lastmod>" in sm)


def main() -> int:
    validate_catalog()
    validate_schema()
    validate_js()
    validate_sensitive()
    validate_html()
    passed = sum(1 for _, ok, _ in results if ok)
    failed = [r for r in results if not r[1]]
    print("\n===== SUMMARY =====")
    print(f"checks: {len(results)} · PASS {passed} · FAIL {len(failed)}")
    for name, _, detail in failed:
        print("  FAIL:", name, "—", detail)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
