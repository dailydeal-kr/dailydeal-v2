#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
수동 검증 결과 임포터 — 운영자(또는 검수 브라우저)가 직접 확인한 결과를 안전하게 반영

※ 이 스크립트에는 무신사 자동 크롤링·우회 코드가 전혀 없다. 네트워크 요청을 하지 않는다.
   사람이 브라우저에서 실제로 확인한 값(가격·옵션창의 사이즈별 재고·확인 시각)을
   CSV 또는 JSON 으로 받아, 검증 규칙을 통과한 행만 products/variants/diff 형태로 정규화한다.

입력 형식
  JSON: [ { ...item }, ... ]  또는  { "items": [ ... ] }
  CSV : 헤더 1행 + 데이터 행. 옵션은 options 컬럼에
        "46:available:5:0;44:sold_out::1"  처럼  size:status:remaining:restock  (restock 0/1) 으로 적는다.

핵심 규칙(작업지시서 2·6·7·14·15절)
  - 확인 시각이 없는 'verified' 상태는 거부한다. (확인하지 않은 값을 확인으로 만들지 않는다)
  - 실패 상태(unverified_error / unverified_blocked / unverified_pending)는
    last_*_verified_at 을 비우거나 기존 값을 유지한다. 절대 현재 시각으로 채우지 않는다.
  - 조건부 할인(conditional_only)은 조건·유효기간 확인일(checked_at)이 있어야 반영한다.
  - 1451636 은 is_restock_confirmed=true 가 아니면 재입고 재등록(restocked)으로 처리하지 않는다.
  - 미래 시각은 거부한다.

사용 예
  python3 manual_verified_importer.py --input verified.csv --base ../../public/data/catalog.json --out out/verified.json
  python3 manual_verified_importer.py --input verified.json --sql out/verified.sql
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

try:
    from . import base
except ImportError:  # 직접 실행할 때
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import base  # type: ignore

KST = timezone(timedelta(hours=9))
REQUIRED = ("source_type", "external_id", "name")
ALLOWED_GROUP = set(base.GROUPS)

STATUS_VERIFIED = set(base.STOCK_VERIFIED)
STATUS_UNVERIFIED = {"unverified_blocked", "unverified_error", "unverified_pending"}


class ValidationError(ValueError):
    pass


def parse_time(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=KST, hour=0, minute=0)
        return dt
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(f"확인 시각 형식이 올바르지 않습니다: {s!r} (ISO 8601 또는 YYYY-MM-DD)")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt


def to_int(value: Any, name: str) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    try:
        n = int(float(str(value).replace(",", "").strip()))
    except ValueError:
        raise ValidationError(f"{name} 은 정수여야 합니다: {value!r}")
    if n < 0:
        raise ValidationError(f"{name} 이 음수입니다: {n}")
    return n


def to_float(value: Any, name: str) -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        raise ValidationError(f"{name} 은 숫자여야 합니다: {value!r}")


def to_bool(value: Any) -> Optional[bool]:
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip().lower()
    if s in ("1", "true", "y", "yes"):
        return True
    if s in ("0", "false", "n", "no"):
        return False
    raise ValidationError(f"불리언 값이 아닙니다: {value!r}")


def parse_options_csv(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for chunk in re.split(r"[;|]", str(text or "")):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split(":")
        if len(parts) < 2:
            raise ValidationError(f"options 형식 오류: {chunk!r} (size:status:remaining:restock)")
        label, status = parts[0].strip(), parts[1].strip()
        remaining = parts[2].strip() if len(parts) > 2 and parts[2].strip() != "" else None
        restock = parts[3].strip() if len(parts) > 3 and parts[3].strip() != "" else None
        if status not in ("available", "sold_out", "restock_notice", "unknown"):
            raise ValidationError(f"옵션 status 오류: {status!r}")
        out.append({
            "option_label": label,
            "size": label,
            "status": status,
            "remaining_count": int(remaining) if remaining is not None else None,
            "restock_notice": to_bool(restock) if restock is not None else None,
        })
    return out


def normalize_row(row: dict[str, Any], *, now: datetime) -> dict[str, Any]:
    for k in REQUIRED:
        if not str(row.get(k, "") or "").strip():
            raise ValidationError(f"필수 항목 누락: {k}")
    source_type = str(row["source_type"]).strip()
    if source_type not in base.SOURCE_TYPES:
        raise ValidationError(f"source_type 오류: {source_type!r}")
    external_id = str(row["external_id"]).strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", external_id):
        raise ValidationError(f"external_id 형식 오류: {external_id!r}")

    price_status = str(row.get("price_check_status", "") or "").strip()
    stock_status = str(row.get("stock_check_status", "") or "").strip()
    if price_status not in base.PRICE_CHECK_STATUSES:
        raise ValidationError(f"price_check_status 오류: {price_status!r} (가능: {base.PRICE_CHECK_STATUSES})")
    if stock_status not in base.STOCK_CHECK_STATUSES:
        raise ValidationError(f"stock_check_status 오류: {stock_status!r} (가능: {base.STOCK_CHECK_STATUSES})")

    price_checked = parse_time(row.get("last_price_verified_at"))
    stock_checked = parse_time(row.get("last_stock_verified_at"))
    limit = now + timedelta(minutes=5)
    for label, dt in (("last_price_verified_at", price_checked), ("last_stock_verified_at", stock_checked)):
        if dt is not None and dt > limit:
            raise ValidationError(f"{label} 이 미래 시각입니다: {dt.isoformat()} — 실제 확인 시각만 입력하세요")

    sale_price = to_int(row.get("sale_price"), "sale_price")
    normal_price = to_int(row.get("normal_price"), "normal_price")
    conditional_price = to_int(row.get("conditional_price"), "conditional_price")
    conditional_rate = to_float(row.get("conditional_discount_rate"), "conditional_discount_rate")
    discount_rate = to_float(row.get("discount_rate"), "discount_rate")

    # 가격 검증 규칙
    if price_status == "verified":
        if sale_price is None:
            raise ValidationError("price_check_status='verified' 인데 sale_price 가 없습니다")
        if price_checked is None:
            raise ValidationError("price_check_status='verified' 인데 last_price_verified_at 이 없습니다 — 확인 시각 없는 검증은 거부")
    elif price_status == "conditional_only":
        if conditional_price is None or not str(row.get("discount_condition", "") or "").strip():
            raise ValidationError("conditional_only 는 conditional_price 와 discount_condition 이 필요합니다")
        if price_checked is None:
            raise ValidationError("conditional_only 인데 조건 확인 시각(last_price_verified_at)이 없습니다")
        if sale_price is None:
            raise ValidationError("conditional_only 는 일반 판매가(sale_price)도 함께 기록해야 합니다")
    else:
        # 미확인 실패 상태 → 확인 시각을 새로 쓰지 않는다.
        if row.get("last_price_verified_at"):
            raise ValidationError(f"{price_status} 상태에는 last_price_verified_at 을 기록하지 않습니다(기존 값 유지)")

    # 재고 검증 규칙
    variants_raw = row.get("variants")
    if variants_raw is None:
        variants_raw = parse_options_csv(row.get("options", ""))
    variants = []
    for v in variants_raw or []:
        lbl = str(v.get("option_label") or v.get("size") or "").strip()
        if not lbl:
            raise ValidationError("variants 항목에 option_label 이 없습니다")
        st = str(v.get("status", "unknown")).strip()
        if st not in ("available", "sold_out", "restock_notice", "unknown"):
            raise ValidationError(f"옵션 status 오류: {st!r}")
        variants.append({
            "option_label": lbl,
            "color": (str(v.get("color")).strip() or None) if v.get("color") not in (None, "") else None,
            "size": (str(v.get("size")).strip() or None) if v.get("size") not in (None, "") else lbl,
            "status": st,
            "remaining_count": to_int(v.get("remaining_count"), "remaining_count"),
            "restock_notice": v.get("restock_notice") if isinstance(v.get("restock_notice"), bool) else to_bool(v.get("restock_notice")),
            "delivery_note": (str(v.get("delivery_note")).strip() or None) if v.get("delivery_note") else None,
            "note": (str(v.get("note")).strip() or None) if v.get("note") else None,
        })

    if stock_status in STATUS_VERIFIED:
        if stock_checked is None:
            raise ValidationError(f"stock_check_status='{stock_status}' 인데 last_stock_verified_at 이 없습니다")
        if not variants:
            raise ValidationError(f"stock_check_status='{stock_status}' 인데 옵션(variants) 확인 결과가 없습니다")
        avail = [v for v in variants if v["status"] == "available"]
        if stock_status in ("verified_available", "verified_limited", "verified_largest_only") and not avail:
            raise ValidationError(f"'{stock_status}' 인데 구매 가능 옵션이 0개입니다")
        if stock_status == "verified_sold_out" and avail:
            raise ValidationError("verified_sold_out 인데 구매 가능 옵션이 있습니다")
        if stock_status == "verified_largest_only":
            sizes = [v["size"] or v["option_label"] for v in variants]
            avail_sizes = [v["size"] or v["option_label"] for v in avail]
            if not base.is_largest_size_only(avail_sizes, sizes):
                raise ValidationError("verified_largest_only 인데 구매 가능 사이즈가 최대 사이즈 하나가 아닙니다")
        if stock_status == "verified_sold_out":
            stock_checked_out = stock_checked
        else:
            stock_checked_out = stock_checked
    else:
        if row.get("last_stock_verified_at"):
            raise ValidationError(f"{stock_status} 상태에는 last_stock_verified_at 을 기록하지 않습니다(기존 값 유지)")
        if stock_status == "unverified_pending" and variants and any(v["status"] == "available" for v in variants):
            raise ValidationError("unverified_pending 인데 구매 가능 옵션이 있습니다 — 실제 확인했으면 verified_* 로 표기하세요")
        stock_checked_out = None

    groups = row.get("groups") or []
    if isinstance(groups, str):
        groups = [g.strip() for g in groups.split(",") if g.strip()]
    for g in groups:
        if g not in ALLOWED_GROUP:
            raise ValidationError(f"groups 값 오류: {g!r}")
    if "conditional" in groups and price_status != "conditional_only":
        raise ValidationError("conditional 그룹은 price_check_status='conditional_only' 여야 합니다")
    if price_status == "conditional_only" and "conditional" not in groups:
        groups = list(groups) + ["conditional"]

    image_url = str(row.get("image_url") or "").strip() or None
    image_license = str(row.get("image_license_status") or "").strip() or ("permission_required" if image_url else "unverified")
    if image_license not in ("unverified", "permission_required", "approved", "owned", "public_domain", "removed"):
        raise ValidationError(f"image_license_status 오류: {image_license!r}")
    if image_license == "approved" and not str(row.get("image_license_note") or "").strip():
        raise ValidationError("image_license_status='approved' 는 승인 근거(image_license_note)가 필요합니다")

    gender = str(row.get("gender") or "unknown").strip() or "unknown"
    if gender not in ("men", "women", "unisex", "unknown"):
        raise ValidationError(f"gender 오류: {gender!r}")
    category_group = str(row.get("category_group") or "unknown").strip() or "unknown"
    if category_group not in ("clothing", "shoes", "bag", "accessories", "other", "unknown"):
        raise ValidationError(f"category_group 오류: {category_group!r}")

    external_restock_ok = to_bool(row.get("is_restock_confirmed")) is True
    if external_id == "1451636" and not external_restock_ok:
        # 작업지시서 7절: 실제 재입고 확인 전 재등록 금지 → 재입고 재등록 표시를 막는다
        row = dict(row)
        row["restock_review_required"] = True

    sizes = [v["size"] or v["option_label"] for v in variants]
    avail_sizes = [v["size"] or v["option_label"] for v in variants if v["status"] == "available"]
    sold_sizes = [v["size"] or v["option_label"] for v in variants if v["status"] == "sold_out"]

    item = {
        "id": f"{source_type}-{external_id}",
        "source_type": source_type,
        "external_id": external_id,
        "goods_no": external_id,
        "brand": (str(row.get("brand") or "").strip() or None),
        "name": str(row["name"]).strip(),
        "sku": (str(row.get("sku") or "").strip() or None),
        "gender": gender,
        "category": (str(row.get("category") or "").strip() or None),
        "category_group": category_group,
        "normal_price": normal_price,
        "sale_price": sale_price,
        "conditional_price": conditional_price,
        "conditional_discount_rate": conditional_rate,
        "discount_rate": discount_rate,
        "discount_condition": (str(row.get("discount_condition") or "").strip() or None),
        "source_url": (str(row.get("source_url") or "").strip() or None),
        "affiliate_url": None,
        "affiliate_status": "none",
        "image_url": image_url,
        "image_license_status": image_license,
        "musinsa_heart_display": (str(row.get("musinsa_heart_display") or "").strip() or None),
        "musinsa_heart_count": to_int(row.get("musinsa_heart_count"), "musinsa_heart_count"),
        "rating": to_float(row.get("rating"), "rating"),
        "review_count": to_int(row.get("review_count"), "review_count"),
        "views_now": to_int(row.get("views_now"), "views_now"),
        "buyers_now": to_int(row.get("buyers_now"), "buyers_now"),
        "purchase_interest": base.compute_purchase_interest(
            to_int(row.get("buyers_now"), "buyers_now"), to_int(row.get("views_now"), "views_now")),
        "ranking_rank": to_int(row.get("ranking_rank"), "ranking_rank"),
        "ranking_checked_at": (str(row.get("ranking_checked_at")).strip() or None) if row.get("ranking_checked_at") else None,
        "all_sizes": sizes or None,
        "available_sizes": avail_sizes or None,
        "sold_out_sizes": sold_sizes or None,
        "options_available": avail_sizes,
        "options_sold_out": sold_sizes,
        "variants": variants,
        "buy_button_enabled": to_bool(row.get("buy_button_enabled")),
        "sale_status": (str(row.get("sale_status") or "on_sale").strip() or "on_sale"),
        "price_check_status": price_status,
        "stock_check_status": stock_status,
        "largest_size_only": bool(variants) and base.is_largest_size_only(avail_sizes, sizes),
        "is_restock": to_bool(row.get("is_restock")) is True,
        "is_restock_confirmed": external_restock_ok,
        "restock_review_required": to_bool(row.get("restock_review_required")) is True,
        "last_price_verified_at": price_checked.isoformat(timespec="seconds") if price_checked else None,
        "last_stock_verified_at": stock_checked_out.isoformat(timespec="seconds") if stock_checked_out else None,
        "freshness": "unknown",
        "is_new": to_bool(row.get("is_new")) is True,
        "groups": groups,
        "is_visible": to_bool(row.get("is_visible")) is not False,
        "exclude_reason": (str(row.get("exclude_reason") or "").strip() or None),
        "labels": row.get("labels") if isinstance(row.get("labels"), list) else [x.strip() for x in str(row.get("labels") or "").split(",") if x.strip()],
        "data_source": (str(row.get("data_source") or "manual_verified_import").strip()),
        "raw_source_note": (str(row.get("raw_source_note") or "").strip() or None),
        "evidence_screenshot": (str(row.get("evidence_screenshot") or "").strip() or None),
        "note": (str(row.get("note") or "").strip() or None),
    }
    return item


def load_rows(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
        if not isinstance(data, list):
            raise ValidationError("JSON 입력은 배열 또는 {items:[...]} 여야 합니다")
        return [dict(r) for r in data]
    reader = csv.DictReader(text.splitlines())
    return [dict(r) for r in reader]


def sql_literal(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "array[" + ", ".join(sql_literal(x) for x in v) + "]::text[]"
    s = str(v).replace("'", "''")
    return "'" + s + "'"


def build_sql(items: list[dict[str, Any]]) -> str:
    lines = ["-- 오늘의 득템 수동 검증 반영 SQL (manual_verified_importer.py 생성)", "begin;", ""]
    for it in items:
        cols = [
            "source_type", "external_id", "seller", "brand", "name", "sku", "gender", "category", "category_group",
            "normal_price", "sale_price", "conditional_price", "conditional_discount_rate", "discount_rate", "discount_condition",
            "source_url", "image_url", "image_license_status", "musinsa_heart_display", "musinsa_heart_count",
            "rating", "review_count", "views_now", "buyers_now", "ranking_rank", "all_sizes", "available_sizes", "sold_out_sizes",
            "buy_button_enabled", "sale_status", "price_check_status", "stock_check_status", "largest_size_only",
            "is_restock", "is_restock_confirmed", "restock_review_required",
            "last_price_verified_at", "last_stock_verified_at", "is_new", "groups", "is_visible", "exclude_reason",
            "labels", "data_source", "raw_source_note", "evidence_screenshot", "note",
        ]
        vals = []
        for c in cols:
            v = it.get(c)
            if c == "seller":
                v = "무신사" if it["source_type"] == "musinsa" else it["source_type"]
            if c == "groups":
                v = "{" + ",".join(it.get("groups") or []) + "}"
                if v == "{}":
                    v = "{}"
                lines.append(f"-- {it['id']} groups={v}")
            vals.append(sql_literal(v))
        lines.append(f"insert into public.products ({', '.join(cols)}) values ({', '.join(vals)})")
        lines.append("on conflict (source_type, external_id) do update set")
        upd = [f"{c} = excluded.{c}" for c in cols if c not in ("source_type", "external_id")]
        lines.append("  " + ", ".join(upd) + ", updated_at = now();")
        # variants: 기존 옵션 중 이 확인에 없는 것은 unknown 으로 남기지 않고 교체
        lines.append(f"delete from public.product_variants where product_id = (select id from public.products where source_type = {sql_literal(it['source_type'])} and external_id = {sql_literal(it['external_id'])});")
        for v in it.get("variants") or []:
            lines.append(
                "insert into public.product_variants (product_id, option_label, color, size, status, remaining_count, restock_notice, delivery_note, note, checked_at) "
                f"select id, {sql_literal(v['option_label'])}, {sql_literal(v.get('color'))}, {sql_literal(v.get('size'))}, {sql_literal(v['status'])}, "
                f"{sql_literal(v.get('remaining_count'))}, {sql_literal(v.get('restock_notice'))}, {sql_literal(v.get('delivery_note'))}, {sql_literal(v.get('note'))}, "
                f"{sql_literal(it.get('last_stock_verified_at'))} from public.products where source_type = {sql_literal(it['source_type'])} and external_id = {sql_literal(it['external_id'])};"
            )
        lines.append("")
    lines.append("commit;")
    return "\n".join(lines)


def compute_diffs(items: list[dict[str, Any]], base_path: Optional[Path]) -> list[dict[str, Any]]:
    previous: dict[str, dict[str, Any]] = {}
    if base_path and base_path.exists():
        try:
            data = json.loads(base_path.read_text(encoding="utf-8"))
            for it in data.get("items", []):
                previous[it.get("id")] = it
        except Exception:
            previous = {}
    diffs = []
    for it in items:
        prev = previous.get(it["id"])
        pc = base.PriceCheck(status=it["price_check_status"], checked_at=it["last_price_verified_at"],
                             sale_price=it.get("sale_price"))
        sc = base.StockCheck(status=it["stock_check_status"], checked_at=it["last_stock_verified_at"],
                             variants=[base.VariantStock(option_label=v["option_label"], status=v["status"],
                                                         remaining_count=v.get("remaining_count")) for v in it.get("variants") or []])
        rec = base.diff_against_previous(source_type=it["source_type"], external_id=it["external_id"],
                                         previous=prev, price_check=pc, stock_check=sc,
                                         in_group="ultra_deal" in (it.get("groups") or []) or not it.get("groups"))
        diffs.append({"external_id": rec.external_id, "diff_type": rec.diff_type, "note": rec.note,
                      "before": rec.before_state, "after": {"sale_price": it.get("sale_price"),
                                                              "price_check_status": it.get("price_check_status"),
                                                              "stock_check_status": it.get("stock_check_status")}})
    return diffs


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="수동 검증 결과 임포터 (무신사 자동 수집 없음)")
    ap.add_argument("--input", required=True, help="검증 결과 CSV 또는 JSON 경로")
    ap.add_argument("--base", default=None, help="기존 catalog.json (diff 비교용, 선택)")
    ap.add_argument("--out", default=None, help="정규화 결과 JSON 출력 경로")
    ap.add_argument("--sql", action="store_true", help="Supabase 적용용 SQL 을 같은 이름의 .sql 로 생성")
    ap.add_argument("--now", default=None, help="검증 기준 시각(ISO, 기본=현재 KST) — 테스트용")
    args = ap.parse_args(argv)

    now = parse_time(args.now) if args.now else datetime.now(KST)
    rows = load_rows(Path(args.input))
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen = set()
    for i, row in enumerate(rows, start=1):
        try:
            item = normalize_row(row, now=now)
            if item["id"] in seen:
                raise ValidationError(f"입력 안에 중복 상품 ID: {item['id']}")
            seen.add(item["id"])
            accepted.append(item)
        except ValidationError as e:
            rejected.append({"row": i, "external_id": row.get("external_id"), "error": str(e)})

    diffs = compute_diffs(accepted, Path(args.base) if args.base else None)
    result = {
        "generated_at": now.isoformat(timespec="seconds"),
        "source": "manual_verified_importer",
        "note": "사람이 브라우저에서 확인한 값만 통과합니다. 확인 시각 없는 verified 상태는 거부됩니다.",
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "rejected": rejected,
        "items": accepted,
        "diffs": diffs,
    }
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"[importer] wrote {out_path} · accepted {len(accepted)} · rejected {len(rejected)}")
        if args.sql:
            sql_path = out_path.with_suffix(".sql")
            sql_path.write_text(build_sql(accepted), encoding="utf-8")
            print(f"[importer] wrote {sql_path}")
    else:
        print(json.dumps({"accepted_count": len(accepted), "rejected_count": len(rejected), "rejected": rejected,
                          "diffs": diffs}, ensure_ascii=False, indent=1))
    return 0 if not rejected else 2


if __name__ == "__main__":
    sys.exit(main())
