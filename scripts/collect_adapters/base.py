#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
오늘의 득템 2단계 — 수집 어댑터 공통 인터페이스 (설계 스켈레톤)

이 패키지에는 무신사 자동 크롤링·우회 코드가 없다.
무신사 통합약관 제11조②9(사전 동의 없는 자동화 수집 금지)·제44조②(지식재산권 정보의
사전 승낙 없는 영리 이용 금지)와 robots.txt(User-agent: * → Disallow: /) 때문에
무신사 상품의 자동 수집은 하지 않는다.

허용된 입력 경로만 구현/설계한다.
  1) manual_verified_importer.py — 운영자(또는 검수 브라우저)가 직접 확인한 결과(CSV/JSON) 반영
  2) coupang_partners_stub.py    — 쿠팡파트너스 공식 Open API(최종 승인 후 키 발급) 어댑터 스텁
  3) 향후: 네이버쇼핑/브랜드 공식몰의 공식 API·제휴 API가 생기면 같은 SourceAdapter 를 구현

모든 어댑터는 다음 상태 모델을 따른다(작업지시서 6·7·14·15절):
  price_check_status : verified | unverified_error | unverified_blocked | conditional_only
  stock_check_status : verified_available | verified_limited | verified_sold_out | verified_largest_only
                       | unverified_blocked | unverified_error | unverified_pending
  run status         : complete | partial | failed  (+ unverified_stock_count 별도)
  diff types         : new | kept | price_down | price_up | sold_out_hidden | ended_hidden
                       | criteria_removed | restocked | price_unverified | stock_unverified
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Iterable, Optional

KST = timezone(timedelta(hours=9))

SOURCE_TYPES = ("musinsa", "coupang_api", "naver", "official_brand", "manual")
GROUPS = ("ultra_deal", "purchase_popular", "ranking_under_50k", "conditional")

PRICE_CHECK_STATUSES = ("verified", "unverified_error", "unverified_blocked", "conditional_only")
STOCK_CHECK_STATUSES = (
    "verified_available", "verified_limited", "verified_sold_out", "verified_largest_only",
    "unverified_blocked", "unverified_error", "unverified_pending",
)
STOCK_VERIFIED = ("verified_available", "verified_limited")

DIFF_TYPES = (
    "new", "kept", "price_down", "price_up", "sold_out_hidden", "ended_hidden",
    "criteria_removed", "restocked", "price_unverified", "stock_unverified",
)

RUN_STATUSES = ("complete", "partial", "failed")

# 작업지시서 5·8·9절 기본 임계값 (site_settings 로 조정)
DEFAULT_CRITERIA = {
    "ultra_deal_target_min": 20,
    "ultra_deal_target_max": 40,
    "ultra_deal_discount_priority": 70,
    "ultra_deal_price_priority_max": 10000,
    "ultra_deal_heart_priority_min": 1000,
    "ultra_deal_rating_priority_min": 4.5,
    "purchase_popular_viewers_min": 1000,
    "purchase_popular_target_max": 20,
    "ranking_price_max": 50000,
    "ranking_target": 20,
    "stale_days": 2,
}


def now_kst_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 데이터 모델
# ---------------------------------------------------------------------------
@dataclass
class VariantStock:
    """옵션(사이즈/색상) 하나의 확인 결과."""
    option_label: str
    status: str                                  # available | sold_out | restock_notice | unknown
    color: Optional[str] = None
    size: Optional[str] = None
    remaining_count: Optional[int] = None        # 화면 'N개 남음' (없으면 None)
    restock_notice: Optional[bool] = None
    delivery_note: Optional[str] = None
    note: Optional[str] = None


@dataclass
class CandidateProduct:
    """수집 후보 1건. 확인하지 않은 값은 반드시 None 으로 둔다(0·빈문자열로 채우지 않는다)."""
    source_type: str
    external_id: str
    brand: Optional[str]
    name: str
    sale_price: Optional[int] = None
    normal_price: Optional[int] = None
    conditional_price: Optional[int] = None
    discount_rate: Optional[float] = None
    discount_condition: Optional[str] = None
    gender: str = "unknown"
    category: Optional[str] = None
    category_group: str = "unknown"
    source_url: Optional[str] = None
    image_url: Optional[str] = None
    image_license_status: str = "unverified"
    rating: Optional[float] = None
    review_count: Optional[int] = None
    musinsa_heart_count: Optional[int] = None
    views_now: Optional[int] = None
    buyers_now: Optional[int] = None
    ranking_rank: Optional[int] = None
    ranking_checked_at: Optional[str] = None
    variants: list[VariantStock] = field(default_factory=list)
    buy_button_enabled: Optional[bool] = None
    labels: list[str] = field(default_factory=list)
    data_source: Optional[str] = None
    raw_source_note: Optional[str] = None

    def available_sizes(self) -> list[str]:
        return [v.size or v.option_label for v in self.variants if v.status == "available"]

    def all_sizes(self) -> list[str]:
        return [v.size or v.option_label for v in self.variants if (v.size or v.option_label)]


@dataclass
class PriceCheck:
    status: str                                  # PRICE_CHECK_STATUSES
    checked_at: Optional[str]                     # 확인 성공 시각. 실패 시 None → 기존 값 유지
    sale_price: Optional[int] = None
    normal_price: Optional[int] = None
    conditional_price: Optional[int] = None
    discount_rate: Optional[float] = None
    discount_condition: Optional[str] = None
    note: Optional[str] = None


@dataclass
class StockCheck:
    status: str                                  # STOCK_CHECK_STATUSES
    checked_at: Optional[str]                     # 확인 성공 시각. 실패 시 None → 기존 값 유지
    variants: list[VariantStock] = field(default_factory=list)
    buy_button_enabled: Optional[bool] = None
    note: Optional[str] = None


@dataclass
class DiffRecord:
    external_id: str
    source_type: str
    diff_type: str
    before_state: Optional[dict[str, Any]] = None
    after_state: Optional[dict[str, Any]] = None
    note: Optional[str] = None


@dataclass
class RunSummary:
    status: str = "failed"
    scanned_count: int = 0
    candidate_count: int = 0
    price_verified_count: int = 0
    stock_verified_count: int = 0
    unverified_stock_count: int = 0
    saved_count: int = 0
    error_summary: Optional[str] = None
    diffs: list[DiffRecord] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 어댑터 인터페이스
# ---------------------------------------------------------------------------
class SourceAdapter(ABC):
    """모든 판매처 어댑터가 구현하는 인터페이스.

    auto_collect_allowed=False 인 어댑터는 fetch_candidates 를 구현하지 않는다.
    """
    source_type: str = ""
    auto_collect_allowed: bool = False

    @abstractmethod
    def fetch_candidates(self, *, limit: int = 100, **kwargs: Any) -> list[CandidateProduct]:
        """공식 API·허용된 경로로 후보 목록을 가져온다. 허용 경로가 없으면 NotImplementedError."""

    def verify_price(self, candidate: CandidateProduct) -> PriceCheck:
        """현재 가격 검증. 실패 시 status='unverified_error' 또는 'unverified_blocked', checked_at=None."""
        raise NotImplementedError

    def verify_stock(self, candidate: CandidateProduct) -> StockCheck:
        """옵션(사이즈/색상) 재고 검증. 실패 시 checked_at=None, status='unverified_error'/'unverified_blocked'."""
        raise NotImplementedError

    def capabilities(self) -> dict[str, bool]:
        return {
            "auto_collect": self.auto_collect_allowed,
            "price_verify": True,
            "stock_verify": False,
        }


# ---------------------------------------------------------------------------
# 선정·비교 규칙 (순수 함수 — 단위 테스트 가능)
# ---------------------------------------------------------------------------
def compute_purchase_interest(buyers_now: Optional[int], viewers_now: Optional[int]) -> Optional[float]:
    """구매 관심도 = 구매 중인 사람 수 ÷ 보고 있는 사람 수 × 100.
    실제 결제 전환율·판매량이 아니므로 그런 표현을 쓰지 않는다. 두 수치가 없으면 None."""
    if buyers_now is None or viewers_now is None or viewers_now <= 0:
        return None
    return round(buyers_now / viewers_now * 100, 2)


def is_largest_size_only(available_sizes: Iterable[str], all_sizes: list[str]) -> bool:
    """구매 가능 사이즈 집합 == {가장 큰 사이즈} 인지 (작업지시서 6절 제외 대상)."""
    avail = list(available_sizes)
    if len(avail) != 1 or not all_sizes:
        return False
    return str(avail[0]) == str(all_sizes[-1])


def classify_stock_status(stock: StockCheck, all_sizes: Optional[list[str]] = None) -> str:
    """옵션 확인 결과를 stock_check_status 로 분류한다.

    - 구매 가능 옵션 0개 → verified_sold_out
    - 최대 사이즈만 남음 → verified_largest_only
    - 구매 가능 옵션에 'N개 남음'이 있거나, 구매 가능 옵션이 전체의 절반 이하(또는 1개) → verified_limited
    - 그 외 → verified_available
    """
    if stock.status not in STOCK_VERIFIED:
        return stock.status
    if not stock.variants:
        return "unverified_pending"
    avail = [v for v in stock.variants if v.status == "available"]
    if not avail:
        return "verified_sold_out"
    sizes = all_sizes or [v.size or v.option_label for v in stock.variants]
    avail_sizes = [v.size or v.option_label for v in avail]
    if is_largest_size_only(avail_sizes, sizes):
        return "verified_largest_only"
    low_count = any(v.remaining_count is not None and v.remaining_count <= 5 for v in avail)
    if low_count or len(avail) == 1 or (len(sizes) > 0 and len(avail) / len(sizes) <= 0.5):
        return "verified_limited"
    return "verified_available"


def select_purchase_popular(
    candidates: Iterable[CandidateProduct],
    *,
    viewers_min: int = DEFAULT_CRITERIA["purchase_popular_viewers_min"],
    target_max: int = DEFAULT_CRITERIA["purchase_popular_target_max"],
) -> list[CandidateProduct]:
    """구매 인기 상품(작업지시서 8절): 보는 중 ≥ viewers_min + 두 수치 모두 확인 + 구매 관심도 내림차순.

    ※ 1단계 실측: 오전 08:14 기준 viewers_min=1000 충족 상품 0개(최대 867명),
       전일 저녁 20:45에는 1,000명 이상 9개. → 수집 시각을 저녁으로 추가하거나 임계값을 조정해야 한다.
    """
    picked = [
        c for c in candidates
        if c.views_now is not None and c.buyers_now is not None and c.views_now >= viewers_min
    ]
    picked.sort(key=lambda c: (compute_purchase_interest(c.buyers_now, c.views_now) or 0), reverse=True)
    return picked[:target_max]


def select_ranking_under_50k(
    ranking_rows: Iterable[dict[str, Any]],
    *,
    exclude_external_ids: set[str],
    price_max: int = DEFAULT_CRITERIA["ranking_price_max"],
    target: int = DEFAULT_CRITERIA["ranking_target"],
    skip_predicate=None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """5만원 이하 인기 랭킹(작업지시서 9절).

    랭킹 1위부터 순서대로: price_max 초과 건너뜀 → 명시적 품절·판매 종료 제외 →
    기존 두 그룹 ID 중복 제외 → target 개 확보. 최소 할인율·하트 기준 미적용.
    ranking_rows 각 항목: {rank, id, price, soldOut, ...}
    반환: (선택된 행 목록, 건너뛴 사유 목록)
    """
    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for row in sorted(ranking_rows, key=lambda r: r.get("rank", 10 ** 9)):
        if row.get("price") is None or int(row["price"]) > price_max:
            continue
        rid = str(row.get("id"))
        if row.get("soldOut"):
            skipped.append({"rank": row.get("rank"), "id": rid, "reason": "sold_out_listing"})
            continue
        if rid in exclude_external_ids:
            skipped.append({"rank": row.get("rank"), "id": rid, "reason": "duplicate_with_other_group"})
            continue
        if skip_predicate is not None and skip_predicate(row):
            skipped.append({"rank": row.get("rank"), "id": rid, "reason": "not_a_product"})
            continue
        selected.append(row)
        if len(selected) >= target:
            break
    return selected, skipped


def diff_against_previous(
    *,
    source_type: str,
    external_id: str,
    previous: Optional[dict[str, Any]],
    price_check: Optional[PriceCheck],
    stock_check: Optional[StockCheck],
    in_group: bool = True,
) -> DiffRecord:
    """이전 상태(previous)와 이번 확인 결과를 비교해 diff_type 을 정한다(작업지시서 15절).

    previous: {sale_price, price_check_status, stock_check_status, is_visible} 또는 None.
    실패한 검증은 기존 확인 시각을 유지하도록 price_unverified / stock_unverified 로만 기록한다.
    """
    def rec(diff_type: str, note: str, after: Optional[dict[str, Any]] = None) -> DiffRecord:
        return DiffRecord(
            external_id=external_id, source_type=source_type, diff_type=diff_type,
            before_state=previous, after_state=after or {}, note=note,
        )

    if previous is None:
        if price_check is None or price_check.status in ("unverified_error", "unverified_blocked"):
            return rec("price_unverified", "신규 후보지만 가격 미확인 — 게시하지 않음")
        return rec("new", "최초 신규 등록")

    # 가격 검증 실패 → 기존 확인 시각 유지, 미확인 상태로 관리
    if price_check is None or price_check.status in ("unverified_error", "unverified_blocked"):
        return rec("price_unverified", "가격 미확인 — 기존 확인일 유지")

    # 명시적 품절 / 판매 종료 (즉시 숨김)
    if stock_check is not None:
        if stock_check.status == "verified_sold_out":
            return rec("sold_out_hidden", "명시적 품절 — 즉시 숨김")
        if stock_check.status == "verified_largest_only":
            return rec("criteria_removed", "가장 큰 사이즈만 남음 — 선정 기준 제외")
        if stock_check.status in ("unverified_error", "unverified_blocked", "unverified_pending"):
            return rec("stock_unverified", "재고 미확인 — 구매 가능 단정 안 함")
        if previous.get("stock_check_status") == "verified_sold_out":
            return rec("restocked", "품절 → 구매 가능 재입고 확인")

    if not in_group:
        return rec("criteria_removed", "선정 기준 미충족")

    prev_price = previous.get("sale_price")
    if price_check.sale_price is not None and prev_price is not None:
        if price_check.sale_price < int(prev_price):
            return rec("price_down", f"가격 인하 {prev_price} → {price_check.sale_price}")
        if price_check.sale_price > int(prev_price):
            return rec("price_up", f"가격 인상 {prev_price} → {price_check.sale_price}")

    return rec("kept", "기존 상품 유지")


def merge_failed_check(existing: dict[str, Any], *, field_prefix: str, error_status: str) -> dict[str, Any]:
    """검증 실패 시 기존 확인 시각(last_*_verified_at)을 절대 덮어쓰지 않는 병합 규칙.

    existing: {'last_price_verified_at': ..., 'price_check_status': ...} 형태
    field_prefix: 'price' 또는 'stock'
    error_status: 'unverified_error' 또는 'unverified_blocked'
    """
    merged = dict(existing)
    merged[f"{field_prefix}_check_status"] = error_status
    # last_{field_prefix}_verified_at 은 병합 결과에서 절대 변경하지 않는다 (원본 유지).
    return merged


def compute_run_status(
    *,
    groups_expected: int = 3,
    groups_complete: int = 0,
    price_verified: int = 0,
    stock_verified: int = 0,
    fatal_error: Optional[str] = None,
) -> str:
    """작업지시서 14절 갱신 상태.

    complete : 세 상품 그룹의 검증 및 저장 성공
    partial  : 일부 상품 그룹만 검증 및 저장 성공
    failed   : 필수 접근 또는 검증 실패 (또는 가격 검증·신규 상품 조사 전체 실패)
    ※ unverified_stock_count 는 status 와 별도로 기록한다.
    """
    if fatal_error:
        return "failed"
    if price_verified == 0:
        return "failed"
    if groups_complete >= groups_expected and stock_verified == price_verified:
        return "complete"
    return "partial"


def needs_stale_banner(last_success_iso: Optional[str], now: datetime, *, stale_days: int = 2) -> bool:
    """마지막 정상 갱신 이후 stale_days 일이 지났으면 공개 화면에 stale 배너를 띄운다."""
    if not last_success_iso:
        return True
    try:
        t = datetime.fromisoformat(last_success_iso)
    except ValueError:
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=KST)
    return (now - t) >= timedelta(days=stale_days)
