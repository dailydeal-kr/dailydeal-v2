#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
쿠팡파트너스 공식 Open API 어댑터 스텁 (설계 스켈레톤 — 실제 호출 없음)

목적
  - 오늘의 득템의 멀티 소스 구조(source_type='coupang_api')를 보여 주고,
    쿠팡파트너스 최종 승인 후 공식 키가 발급되면 바로 연결할 수 있는 자리를 만든다.
  - 공식 문서 기준(1단계 검증에서 확인한 범위):
      · 최종 승인된 파트너에게 Access Key / Secret Key 발급 → HMAC 서명
      · POST /v2/providers/affiliate_open_api/apis/openapi/v1/deeplink          (딥링크 변환)
      · GET  /v2/providers/affiliate_open_api/apis/openapi/v1/products/search   (상품 검색, keyword, limit≤10)
      · 일별 클릭·실적 리포팅 API 별도
    ※ 호출 한도 수치는 출처가 엇갈려(과거 1시간 10회 vs 최근 1분 50회) 공식 문서 재확인 필요 → 상수는 보수적으로 둔다.
    ※ 승인 전에는 어떤 수익도 발생한다고 표시하지 않고 affiliate_status='pending'/'none' 로 둔다.

환경 변수(값은 절대 코드·저장소에 넣지 않는다):
  COUPANG_ACCESS_KEY, COUPANG_SECRET_KEY, COUPANG_PARTNER_ID

이 파일은 자격 증명이 없으면 NotConfiguredError 를 내고 아무 요청도 보내지 않는다.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from .base import CandidateProduct, PriceCheck, SourceAdapter, StockCheck

API_HOST = "https://api-gateway.coupang.com"
SEARCH_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/search"
DEEPLINK_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink"

# 공식 문서 재확인 전까지 보수적으로 잡은 호출 간격(초) — 실제 한도가 확인되면 조정
MIN_SECONDS_BETWEEN_CALLS = 2.0


class NotConfiguredError(RuntimeError):
    """승인·자격 증명이 없어 호출할 수 없을 때."""


@dataclass
class CoupangCredentials:
    access_key: str
    secret_key: str
    partner_id: Optional[str] = None

    @classmethod
    def from_env(cls) -> "CoupangCredentials":
        access = os.environ.get("COUPANG_ACCESS_KEY", "").strip()
        secret = os.environ.get("COUPANG_SECRET_KEY", "").strip()
        if not access or not secret:
            raise NotConfiguredError(
                "쿠팡파트너스 최종 승인 후 발급되는 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 없습니다. "
                "승인 전에는 호출하지 않습니다."
            )
        return cls(access_key=access, secret_key=secret, partner_id=os.environ.get("COUPANG_PARTNER_ID") or None)


def build_authorization(credentials: CoupangCredentials, method: str, request_path: str,
                        now: Optional[datetime] = None) -> str:
    """쿠팡파트너스 HMAC 서명 생성 (설계).

    서명 원문 = datetime + method + path (query string 포함)
    서명 = HMAC-SHA256(secret_key, 서명 원문) → hex
    Authorization 헤더 = "CEA algorithm=HmacSHA256, access-key={access}, signed-date={datetime}, signature={signature}"
    datetime 형식 = yyMMdd'T'HHmmss'Z' (UTC)
    """
    if not request_path.startswith("/"):
        raise ValueError("request_path 는 '/' 로 시작해야 합니다.")
    now = now or datetime.now(timezone.utc)
    signed_date = now.astimezone(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    message = signed_date + method.upper() + request_path
    signature = hmac.new(credentials.secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    return (
        "CEA algorithm=HmacSHA256, "
        f"access-key={credentials.access_key}, "
        f"signed-date={signed_date}, "
        f"signature={signature}"
    )


def validate_endpoint(url: str) -> str:
    """요청 URL 이 쿠팡 공식 API 호스트인지 확인한다(오설정 방지)."""
    p = urlparse(url)
    if p.scheme != "https" or p.netloc != urlparse(API_HOST).netloc:
        raise ValueError("쿠팡 공식 API 호스트가 아닙니다: " + url)
    return p.path + (("?" + p.query) if p.query else "")


class CoupangPartnersAdapter(SourceAdapter):
    """쿠팡파트너스 공식 Open API 어댑터(스텁).

    - fetch_candidates: 최종 승인·키 발급 후 products/search 를 호출하도록 구현할 자리.
      지금은 키가 없으면 NotConfiguredError, 키가 있어도 실제 네트워크 호출은 하지 않고
      'dry_run_request' 만 반환한다(2단계는 설계 단계로 외부 호출 금지).
    - 쿠팡 상품은 공식 API 응답에 옵션별 재고가 없으므로 verify_stock 은 항상
      'unverified_pending'(재고 미확인)으로 두고, 구매 가능으로 단정하지 않는다.
    """
    source_type = "coupang_api"
    auto_collect_allowed = True   # 공식 Open API 승인 후에만 실제 활성화

    def __init__(self, credentials: Optional[CoupangCredentials] = None, *, dry_run: bool = True):
        self.credentials = credentials
        self.dry_run = dry_run

    def capabilities(self) -> dict[str, bool]:
        return {"auto_collect": True, "price_verify": True, "stock_verify": False, "official_api": True}

    def dry_run_request(self, keyword: str, limit: int = 10) -> dict[str, Any]:
        """실제 전송 없이 서명 헤더까지 만들어 보는 점검용."""
        creds = self.credentials or CoupangCredentials.from_env()
        if not (1 <= limit <= 10):
            raise ValueError("products/search 의 limit 은 최대 10 입니다(공식 문서).")
        path_with_query = f"{SEARCH_PATH}?keyword={keyword}&limit={limit}"
        return {
            "method": "GET",
            "url": API_HOST + path_with_query,
            "headers": {"Authorization": build_authorization(creds, "GET", path_with_query)},
            "dry_run": True,
        }

    def deeplink_request(self, urls: list[str]) -> dict[str, Any]:
        """딥링크 변환 요청(설계). 실제 전송 없음."""
        creds = self.credentials or CoupangCredentials.from_env()
        body = {"coupangUrls": urls[:20]}
        return {
            "method": "POST",
            "url": API_HOST + DEEPLINK_PATH,
            "headers": {"Authorization": build_authorization(creds, "POST", DEEPLINK_PATH),
                        "Content-Type": "application/json"},
            "body": body,
            "dry_run": True,
        }

    def fetch_candidates(self, *, limit: int = 10, keyword: str = "", **kwargs: Any) -> list[CandidateProduct]:
        if self.credentials is None:
            try:
                CoupangCredentials.from_env()
            except NotConfiguredError:
                raise
        # 2단계에서는 외부 호출을 하지 않는다. 승인 후 구현 시:
        #   1) throttle(MIN_SECONDS_BETWEEN_CALLS) 지키며 SEARCH_PATH 호출
        #   2) 응답의 productId → external_id, productName → name, productPrice → sale_price(문자열→정수)
        #   3) 재고는 공식 응답에 없으므로 stock_check_status='unverified_pending'
        #   4) affiliate_url 은 deeplink 응답의 landingUrl (승인 후) — affiliate_status='approved'
        raise NotConfiguredError(
            "쿠팡파트너스 어댑터는 스텁입니다. 최종 승인과 공식 문서 확인 후 이 메서드를 구현하세요(dry_run_request 로 서명 점검 가능)."
        )

    def verify_price(self, candidate: CandidateProduct) -> PriceCheck:
        return PriceCheck(status="unverified_error", checked_at=None, note="쿠팡 어댑터 스텁: 가격 검증 미구현")

    def verify_stock(self, candidate: CandidateProduct) -> StockCheck:
        return StockCheck(status="unverified_pending", checked_at=None, note="쿠팡 공식 API에 옵션 재고 없음 — 재고 미확인")


if __name__ == "__main__":
    # 자격 증명 없이 서명 구조만 자기 점검(가짜 키로 로컬 계산만; 네트워크 호출 없음)
    demo = CoupangCredentials(access_key="<placeholder-access>", secret_key="<placeholder-secret>")
    adapter = CoupangPartnersAdapter(demo)
    req = adapter.dry_run_request("패딩", limit=5)
    print("dry_run method:", req["method"])
    print("dry_run url   :", req["url"])
    print("auth header   :", req["headers"]["Authorization"][:80], "...")
    print("※ 실제 호출·실제 키 아님 — 구조 확인용 출력입니다.")
