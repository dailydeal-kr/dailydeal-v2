# -*- coding: utf-8 -*-
"""오늘의 득템 수집 어댑터 패키지 (설계 스켈레톤).
무신사 자동 크롤링/우회 코드 없음 — 수동 검증 임포터와 쿠팡 공식 Open API 스텁만 포함한다.
"""
from .base import (  # noqa: F401
    CandidateProduct, VariantStock, PriceCheck, StockCheck, DiffRecord, RunSummary,
    SourceAdapter, compute_purchase_interest, is_largest_size_only, select_purchase_popular,
    select_ranking_under_50k, diff_against_previous, compute_run_status, merge_failed_check,
)
