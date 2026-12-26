#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
오늘의 득템(Daily Deal) 2단계 — 프로토타입용 실제 검증 데이터 시드 생성기

원칙(작업지시서 2·6·7·8·9·13·14·15절):
  - 실제로 확인된 자료만 읽는다.
      1) work/dailydeal-v2-phase1/feasibility.md
         (2026-12-26 08:38~08:53 KST 브라우저 옵션창 직접 확인 6개 + 1451636 + 990원 이벤트 2개)
      2) work/dailydeal-v2-phase1/raw/rank_199_000_all_parsed.json
         (2026-12-26 08:14:56 KST 무신사 전체 랭킹 1~203위 파싱본)
      3) downloads/highprice-winter/candidates.json
         (2026-12-25 KST 옵션 재고 검증 고단가 아우터 28개 + 미확인 제외 3개)
  - 임의/가짜 샘플 상품, 허구 가격·재고·순위·판매량·제휴 수익을 만들지 않는다.
  - 확인하지 않은 값은 null 로 둔다(화면에서 "미확인"으로 표시).
  - 가격/재고 확인 시각을 실제 값 그대로 남기고, 실패/미확인 상태를 성공으로 바꾸지 않는다.
  - 산출물: public/data/catalog.json

네트워크 요청 없음 · 무신사 자동 크롤링/우회 없음 (읽기 전용 로컬 파일만 사용).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve()
PHASE2 = HERE.parents[1]                      # work/dailydeal-v2-phase2
WS = HERE.parents[3]                          # /workspace

FEASIBILITY = WS / "work/dailydeal-v2-phase1/feasibility.md"
RANK_JSON = WS / "work/dailydeal-v2-phase1/raw/rank_199_000_all_parsed.json"
CAND_JSON = WS / "downloads/highprice-winter/candidates.json"
SCREENSHOT_DIR = WS / "work/dailydeal-v2-phase1/screenshots"
OUT_PATH = PHASE2 / "public/data/catalog.json"

KST = timezone(timedelta(hours=9))
DATA_AS_OF = "2026-12-26T09:15:00+09:00"      # 데이터 기준 시각 (KST)
RANK_CHECKED_AT = "2026-12-26T08:14:56+09:00"  # 랭킹 응답 information.updatedAt
RANK_DATE = "2026-12-26"
PREV_DAY = "2026-12-25"
TODAY = "2026-12-26"

MUSINSA_PRODUCT_URL = "https://www.musinsa.com/products/{goods_no}"

# ---------------------------------------------------------------------------
# 1) 2026-12-26 08:39~08:53 KST 브라우저 옵션창 직접 확인 상품
#    (feasibility.md §2-2 ①~⑥, §4-3, §4-4 원문 그대로)
#    검증 스크립트가 feasibility.md 본문과 스크린샷 파일 존재 여부를 실제로 확인한다.
# ---------------------------------------------------------------------------
V_AVAILABLE = "verified_available"
V_LIMITED = "verified_limited"


def _opt(size, status, remaining=None, restock=False, delivery=None, note=None):
    return {
        "option_label": size,
        "color": None,
        "size": size,
        "status": status,               # available | sold_out
        "remaining_count": remaining,
        "restock_notice": restock,
        "delivery_note": delivery,
        "note": note,
    }


VERIFIED_TODAY = [
    {
        "goods_no": "2670700",
        "brand": "엘무드(LMOOD)",
        "name": "서킷 레이서 자켓 블랙",
        "gender": "men",
        "category": "아우터 > 레더/라이더스 재킷",
        "category_group": "clothing",
        "normal_price": 298000,
        "sale_price": 89400,
        "discount_rate": 70,
        "musinsa_heart_display": "9.5천",
        "rating": 4.9,
        "review_count": 1673,
        "labels": ["결산 빅세일", "무신사단독", "아울렛"],
        "image_url": "https://image.msscdn.net/images/goods_img/20220719/2670700/2670700_17967925628065_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("44", "sold_out", restock=True, note="재입고 알림"),
            _opt("46", "available", delivery="12.29(화) 도착 예정"),
            _opt("48", "sold_out", restock=True, note="재입고 알림"),
            _opt("50", "sold_out", restock=True, note="재입고 알림"),
        ],
        "is_restock": True,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:39:00+09:00",
        "screenshot": "2670700-option-panel-2026-12-26-083937.png",
        "source_section": "feasibility.md §2-2 ①",
        "note": "전일(12-25) 후보 데이터에서는 44·46·48·50 전 사이즈 재고 있음이었으나, 12-26 08:39 옵션창에서 3개 사이즈가 품절로 바뀜(재고 변동이 매우 빠름). 최대 사이즈 50은 품절, 남은 것은 중간 사이즈 46 하나뿐.",
    },
    {
        "goods_no": "4446080",
        "brand": "메종미네드(MAISON MINED)",
        "name": "BLACK OVER MA-1",
        "gender": "men",
        "category": "아우터 > 블루종/MA-1",
        "category_group": "clothing",
        "normal_price": 259000,
        "sale_price": 103600,
        "discount_rate": 60,
        "musinsa_heart_display": "2천",
        "rating": 4.8,
        "review_count": 2368,
        "labels": ["무신사단독", "아울렛"],
        "image_url": "https://image.msscdn.net/images/goods_img/20240919/4446080/4446080_17316403676912_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("S", "available", delivery="12.29(화) 도착 예정"),
            _opt("M", "available"),
            _opt("L", "available", remaining=5, delivery="12.29(화) 도착 예정"),
        ],
        "is_restock": True,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:53:00+09:00",
        "screenshot": "4446080-option-panel-2026-12-26-085315.png",
        "source_section": "feasibility.md §2-2 ②",
        "note": "S·M·L 3/3 구매 가능, L은 '5개 남음'. 페이지 하단 '메종미네드 브랜드 배송/CS 일시 중단 안내(12/25~12/27)' 모달을 확인해야 옵션 선택 가능.",
    },
    {
        "goods_no": "2653653",
        "brand": "무신사 스탠다드 우먼",
        "name": "우먼즈 신세틱 레더 푸퍼 숏 패딩 재킷 [블랙]",
        "gender": "women",
        "category": "아우터 > 숏패딩/헤비 아우터",
        "category_group": "clothing",
        "normal_price": 159900,
        "sale_price": 79890,
        "discount_rate": 50,
        "musinsa_heart_display": "0",
        "rating": 4.8,
        "review_count": 332,
        "labels": ["결산 빅세일", "무신사단독", "아울렛"],
        "image_url": "https://image.msscdn.net/images/goods_img/20220708/2653653/2653653_17616154298470_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("XS", "available", delivery="모레(월) 도착보장"),
            _opt("S", "available", delivery="12.29 도착보장"),
            _opt("M", "available", remaining=5, delivery="12.29 도착보장"),
            _opt("L", "sold_out"),
        ],
        "is_restock": False,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:43:00+09:00",
        "screenshot": "2653653-option-panel-2026-12-26-084355.png",
        "source_section": "feasibility.md §2-2 ③",
        "note": "첫 옵션창 열기에서 '옵션 정보를 불러오지 못했습니다.' 오류 → 새로고침 후 정상 로드. XS·S·M 구매 가능(M 5개 남음), L 품절(재입고 알림 버튼 없음). 하트 수는 화면 표시 0(로그인 전 표시값). 다른 색상(브라운)은 별도 상품.",
    },
    {
        "goods_no": "5568780",
        "brand": "디스커버리 익스페디션",
        "name": "여성 레스터G 구스다운 롱패딩 (BLACK)",
        "gender": "women",
        "category": "스포츠·레저 > 아우터 > 롱 패딩/롱 헤비 아우터",
        "category_group": "clothing",
        "normal_price": 439000,
        "sale_price": 263400,
        "discount_rate": 40,
        "musinsa_heart_display": "5.4천",
        "rating": 4.8,
        "review_count": 124,
        "labels": ["결산 빅세일", "2026년 11월 롱패딩/헤비 아우터 1위"],
        "image_url": "https://image.msscdn.net/images/goods_img/20251002/5568780/5568780_17622228052587_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("85", "sold_out", restock=True, note="재입고 알림"),
            _opt("90", "available", delivery="12.29 도착 예정"),
            _opt("95", "available"),
            _opt("100", "available"),
            _opt("105", "sold_out", restock=True, note="재입고 알림"),
        ],
        "is_restock": True,
        "stock_check_status": V_AVAILABLE,
        "checked_at": "2026-12-26T08:44:00+09:00",
        "screenshot": "5568780-option-panel-2026-12-26-084431.png",
        "source_section": "feasibility.md §2-2 ④",
        "note": "90·95·100 구매 가능(3/5), 85·105 품절(재입고 알림). 일반 스토어(아울렛 아님). 상품문의에 재입고 일정 문의(답변완료 26.12.22) 존재. 다른 색상(CREAM/L/BEIGE/D.Khaki/D.GREY)은 별도 상품.",
    },
    {
        "goods_no": "2098793",
        "brand": "위더로드(WETHEROAD)",
        "name": "WTRD5205 제롬 스퀘어토 첼시부츠 블랙 [250~290MM]",
        "gender": "unisex",
        "category": "신발 > 부츠/워커 > 앵클/숏 부츠",
        "category_group": "shoes",
        "normal_price": 129000,
        "sale_price": 58050,
        "discount_rate": 55,
        "musinsa_heart_display": "1.4만",
        "rating": 4.8,
        "review_count": 2371,
        "labels": ["결산 빅세일", "무신사단독", "아울렛"],
        "image_url": "https://image.msscdn.net/images/goods_img/20210830/2098793/2098793_1_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("230", "available"),
            _opt("235", "available"),
            _opt("240", "available"),
            _opt("245", "available", remaining=4),
            _opt("250", "available"),
            _opt("255", "available"),
            _opt("260", "available"),
            _opt("265", "available"),
            _opt("270", "available", remaining=4),
            _opt("275", "available", remaining=5),
            _opt("280", "available", remaining=3),
            _opt("285", "sold_out"),
            _opt("290", "sold_out"),
        ],
        "is_restock": False,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:44:00+09:00",
        "screenshot": "2098793-option-panel-2026-12-26-084459.png",
        "source_section": "feasibility.md §2-2 ⑤",
        "note": "230~280 11/13 구매 가능, 285·290 품절(재입고 알림 없음). 245(4개)·270(4개)·275(5개)·280(3개)은 'N개 남음'으로 임박.",
    },
    {
        "goods_no": "1643829",
        "brand": "세컨모놀로그",
        "name": "유틸리티 후드 숏 패딩 점퍼 [LGRAY]_SEJP010LGRAY",
        "gender": "unisex",
        "category": "아우터 > 숏패딩/헤비 아우터",
        "category_group": "clothing",
        "normal_price": 149000,
        "sale_price": 52150,
        "discount_rate": 65,
        "musinsa_heart_display": "5천",
        "rating": 4.8,
        "review_count": 774,
        "labels": ["결산 빅세일", "무신사단독", "아울렛"],
        "image_url": "https://image.msscdn.net/images/goods_img/20201012/1643829/1643829_17593740490645_500.jpg",
        "buy_button_enabled": True,
        "options": [
            _opt("XS", "sold_out", restock=True, note="재입고 알림"),
            _opt("S", "available", delivery="12.29 도착 예정"),
            _opt("M", "available", remaining=3),
            _opt("L", "sold_out", restock=True, note="재입고 알림"),
        ],
        "is_restock": True,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:43:00+09:00",
        "screenshot": "1643829-option-panel-2026-12-26-084314.png",
        "source_section": "feasibility.md §2-2 ⑥",
        "sku": "SEJP010LGRAY",
        "note": "S·M 구매 가능(2/4), M은 '3개 남음'. XS·L 품절(재입고 알림).",
    },
    {
        "goods_no": "1451636",
        "brand": "랩원오원(LAB101)",
        "name": "사이드 컷팅 워싱 스트레이트 데님 팬츠 (MID BLUE)",
        "gender": "unisex",
        "category": "바지 > 데님 팬츠",
        "category_group": "clothing",
        "normal_price": 109000,
        "sale_price": 8320,
        "discount_rate": 92,
        "musinsa_heart_display": "1.2천",
        "rating": 4.8,
        "review_count": 818,
        "labels": ["결산 빅세일", "아울렛", "최저가 도전"],
        "image_url": None,   # 1단계 검증에서 이미지 URL 확인 기록 없음 → 지어내지 않음
        "buy_button_enabled": True,
        "options": [
            _opt("26", "available", delivery="12.29(화) 도착 예정"),
            _opt("28", "available", delivery="12.29(화) 도착 예정"),
            _opt("30", "sold_out"),
            _opt("32", "sold_out"),
        ],
        "is_restock": False,
        "stock_check_status": V_LIMITED,
        "checked_at": "2026-12-26T08:47:00+09:00",
        "screenshot": "1451636-option-panel-2026-12-26-084728.png",
        "source_section": "feasibility.md §4-4",
        "list_sale_price": 9900,
        "raw_discount_rate_field": 91,
        "is_restock_confirmed": False,
        "restock_review_required": True,
        "note": "판매중·26·28 구매 가능(2/4), 30·32 품절(재입고 알림 없음). salePrice 9,900·finalPrice 8,320(discountRate 필드 91·화면 표시 92%·'최저가 도전' isLowestPrice). 배송 '12.29(화) 도착 예정·도착 확률 76%'. 작업지시서 7절: 실제 재입고가 확인되기 전까지 재등록 금지 → 무신사가 '재입고'라고 명시한 표시·이력은 미확인(현재 판매중·재고 있음만 확인)이므로 운영자 재입고 확인 검토 필요(restock_review_required=true).",
    },
    {
        "goods_no": "7861581",
        "brand": "무신사(MUSINSA)",
        "name": "[990원 이벤트] 힛탠다드 크루 넥 긴소매 언더셔츠 (2 colors)",
        "gender": "unisex",
        "category": "홈웨어",
        "category_group": "clothing",
        "normal_price": 15900,
        "sale_price": 15900,              # 일반 판매가 (조건부 990원과 분리)
        "conditional_price": 990,
        "conditional_discount_rate": 94,
        "discount_rate": None,            # 일반 판매가 기준 할인 없음
        "discount_condition": "힛탠다드 990 이벤트: 무신사 스탠다드 온라인 첫 구매 고객 또는 최근 1년간 무신사 스탠다드·우먼·키즈·홈&프로덕트·뷰티 구매 이력이 없는 고객 대상. 최소 주문 금액 1천원 이상 상품 주문 시 990원 이벤트 상품 팝업 경유(장바구니에 힛탠다드 상품을 넣고 함께 구매). 1회 구매 시 최대 1개. 속옷류 특성상 환불·교환 불가. 이벤트 12.03(목)~12.31(목), 상품 소진 시 조기 종료 가능. 대상자 여부는 로그인 계정 구매 이력으로 판정되어 비로그인 검증 불가.",
        "musinsa_heart_display": "6.2천",
        "rating": 4.9,
        "review_count": 1141,
        "labels": ["990원 이벤트", "힛탠다드", "첫구매"],
        "image_url": None,                # 1단계 검증에서 이미지 URL 확인 기록 없음
        "buy_button_enabled": False,      # 구매하기 버튼 없음(장바구니만)
        "options": [],
        "is_restock": False,
        "verified_row": True,
        "group": "conditional",
        "price_check_status": "conditional_only",
        "stock_check_status": "unverified_pending",
        "checked_at": "2026-12-26T08:46:00+09:00",
        "rechecked_at": "2026-12-26T08:51:00+09:00",
        "screenshot": "7861581-product-page-2026-12-26-084631.png",
        "event_screenshot": "990-event-notice-2026-12-26-084946.png",
        "source_section": "feasibility.md §4-1, §4-3",
        "sku": "MMFUTBE03",
        "option_summary_text": "컬러 01.블랙·02.화이트 × 사이즈 M·L·XL·2XL = 8개 조합 (옵션 목록 품절 표시 없음 — 컬러 드롭다운에서 블랙·화이트 선택 가능 확인, 옵션창 사이즈별 재고는 미확인)",
        "note": "구매하기 버튼 없음 — 장바구니 버튼만, '1회 구매 시 최대 1개 구매 가능'. isOutOfStock=false·isSellPeriod=true·isLimitedDc=true·limitedMaxQuantity=1. 조건부 990원 가격을 일반 판매가격으로 표시하지 않음. 이벤트 페이지(https://www.musinsa.com/content/1570350387181446249) 08:49~08:50 확인. 2026년 12월 3주차 속옷/홈웨어 3위.",
    },
    {
        "goods_no": "7861580",
        "brand": "무신사(MUSINSA)",
        "name": "[990원 이벤트] 힛탠다드 우먼즈 크루 넥 긴소매 언더셔츠 (2 colors)",
        "gender": "women",
        "category": "홈웨어",
        "category_group": "clothing",
        "normal_price": 15900,
        "sale_price": 15900,
        "conditional_price": 990,
        "conditional_discount_rate": 94,
        "discount_rate": None,
        "discount_condition": "힛탠다드 990 이벤트: 무신사 스탠다드 온라인 첫 구매 고객 또는 최근 1년간 무신사 스탠다드·우먼·키즈·홈&프로덕트·뷰티 구매 이력이 없는 고객 대상. 최소 주문 금액 1천원 이상 상품 주문 시 990원 이벤트 상품 팝업 경유(장바구니에 힛탠다드 상품을 넣고 함께 구매). 1회 구매 시 최대 1개. 속옷류 특성상 환불·교환 불가. 이벤트 12.03(목)~12.31(목), 상품 소진 시 조기 종료 가능. 대상자 여부는 로그인 계정 구매 이력으로 판정되어 비로그인 검증 불가.",
        "musinsa_heart_display": "7.4천",
        "rating": 4.8,
        "review_count": 637,
        "labels": ["990원 이벤트", "힛탠다드", "첫구매"],
        "image_url": None,
        "buy_button_enabled": False,
        "options": [],
        "is_restock": False,
        "verified_row": True,
        "group": "conditional",
        "price_check_status": "conditional_only",
        "stock_check_status": "unverified_pending",
        "checked_at": "2026-12-26T08:46:00+09:00",
        "screenshot": None,
        "event_screenshot": "990-event-notice-2026-12-26-084946.png",
        "source_section": "feasibility.md §4-2, §4-3",
        "sku": "MWFUTBE02",
        "option_summary_text": "컬러 01.블랙·02.화이트 × 사이즈 XS·S·M·L = 8개 조합 (옵션창 사이즈별 재고는 미확인)",
        "note": "구매하기 버튼 없음 — 장바구니만, '1회 구매 시 최대 1개'. isOutOfStock=false·isSellPeriod=true. 조건부 990원 가격을 일반 판매가격으로 표시하지 않음. 2026년 12월 3주차 홈웨어 3위.",
    },
]

EVENT_990 = {
    "name": "힛탠다드 990 이벤트",
    "source_url": "https://www.musinsa.com/content/1570350387181446249",
    "period_start": "2026-12-03",
    "period_end": "2026-12-31",
    "early_end_on_sellout": True,
    "checked_at": "2026-12-26T08:49:00+09:00",
    "terms": [
        "무신사 스탠다드 온라인 첫 구매 고객 또는 최근 1년간 구매 이력이 없는 고객 대상",
        "최근 1년간 무신사 스탠다드·우먼·키즈·홈 & 프로덕트·뷰티 중 하나라도 온라인 구매 이력이 있으면 제외",
        "최소 주문 금액 1천원 이상 상품 주문 시 990원 이벤트 상품이 팝업으로 표시(장바구니에 힛탠다드 상품을 넣고 함께 구매)",
        "12.03(목)~12.31(목) 진행, 이벤트 상품 소진 시 조기 종료될 수 있음",
        "속옷류 특성상 환불·교환 불가",
        "상품당 1회 구매 시 최대 1개 구매 가능",
    ],
    "unverifiable": "대상자 여부(최근 1년 구매 이력)는 로그인 계정 데이터로 판정되어 비로그인으로는 검증 불가",
}

# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------
SIZE_ONLY = re.compile(r"^(XS|S|M|L|XL|2XL|3XL|\d{2,3}(\.\d)?)$")


def parse_people(add_list, kind):
    """'246명이 보는 중' / '3.5천명이 보는 중' → 정수 (없으면 None)"""
    text = " ".join(add_list or [])
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(천|만)?\s*명이\s*" + re.escape(kind), text)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    if unit == "천":
        val *= 1000
    elif unit == "만":
        val *= 10000
    return int(round(val))


def option_summary(variants):
    """옵션 목록(variants) → 화면 표시용 요약 문자열"""
    parts = []
    for v in variants:
        if v["status"] == "available":
            t = v["option_label"] + " 구매가능"
            notes = []
            if v.get("remaining_count") is not None:
                notes.append(f"{v['remaining_count']}개 남음")
            if v.get("delivery_note"):
                notes.append(v["delivery_note"])
            if notes:
                t += "(" + ", ".join(notes) + ")"
            parts.append(t)
    sold = []
    for v in variants:
        if v["status"] == "sold_out":
            t = v["option_label"] + " 품절"
            if v.get("restock_notice"):
                t += "(재입고 알림)"
            sold.append(t)
    out = " · ".join(parts)
    if sold:
        out += (" · " if out else "") + " · ".join(sold)
    return out


def base_item(goods_no, source_type="musinsa"):
    return {
        "id": f"{source_type}-{goods_no}",
        "source_type": source_type,
        "external_id": str(goods_no),
        "goods_no": str(goods_no),
        "seller": "무신사",
        "brand": None,
        "name": None,
        "model_name": None,
        "sku": None,
        "gender": "unknown",
        "category": None,
        "category_group": "unknown",
        "normal_price": None,
        "sale_price": None,
        "conditional_price": None,
        "conditional_discount_rate": None,
        "discount_rate": None,
        "discount_condition": None,
        "source_url": MUSINSA_PRODUCT_URL.format(goods_no=goods_no),
        "affiliate_url": None,
        "affiliate_status": "none",
        "image_url": None,
        "image_license_status": "unverified",
        "musinsa_heart_count": None,
        "musinsa_heart_display": None,
        "self_like_count": 0,
        "rating": None,
        "review_count": None,
        "public_sales_display": None,
        "views_display": None,
        "views_now": None,
        "buyers_now": None,
        "purchase_interest": None,
        "ranking_rank": None,
        "ranking_checked_at": None,
        "all_sizes": None,
        "available_sizes": None,
        "sold_out_sizes": None,
        "options_available": [],
        "options_sold_out": [],
        "option_summary_text": None,
        "variants": [],
        "buy_button_enabled": None,
        "sale_status": "unknown",
        "price_check_status": "unverified_pending",
        "stock_check_status": "unverified_pending",
        "largest_size_only": False,
        "is_restock_confirmed": False,
        "restock_review_required": False,
        "last_price_verified_at": None,
        "last_stock_verified_at": None,
        "first_listed_at": None,
        "last_seen_at": DATA_AS_OF,
        "relisted_at": None,
        "checked_precision": None,
        "freshness": "unknown",
        "is_new": False,
        "groups": [],
        "is_visible": True,
        "exclude_reason": None,
        "sort_order": 0,
        "labels": [],
        "data_source": None,
        "raw_source_note": None,
        "evidence_screenshot": None,
        "note": None,
    }


def check_screenshot(name):
    if not name:
        return None
    p = SCREENSHOT_DIR / name
    if not p.exists():
        raise SystemExit(f"[seed] 스크린샷 파일이 없습니다: {p}")
    return "work/dailydeal-v2-phase1/screenshots/" + name


def largest_only(available, all_sizes):
    """구매 가능 사이즈 집합 == {가장 큰 사이즈} 인지 (작업지시서 6절)"""
    if not available or not all_sizes or len(available) != 1:
        return False
    return available[0] == all_sizes[-1]


def build_verified_today(feas_text, order_start):
    items = []
    for i, rec in enumerate(VERIFIED_TODAY):
        gid = rec["goods_no"]
        # 실제 검증 문서에 이 상품과 확인 시각이 기록돼 있는지 교차 확인
        if gid not in feas_text:
            raise SystemExit(f"[seed] feasibility.md 에 goodsNo {gid} 기록 없음")
        hhmm = rec["checked_at"][11:16]
        if hhmm not in feas_text:
            raise SystemExit(f"[seed] feasibility.md 에 확인 시각 {hhmm} 기록 없음")
        if rec.get("screenshot") and rec["screenshot"] not in feas_text:
            raise SystemExit(f"[seed] feasibility.md 에 스크린샷 {rec['screenshot']} 언급 없음")

        it = base_item(gid)
        it.update({
            "brand": rec["brand"],
            "name": rec["name"],
            "sku": rec.get("sku"),
            "gender": rec["gender"],
            "category": rec["category"],
            "category_group": rec["category_group"],
            "normal_price": rec["normal_price"],
            "sale_price": rec["sale_price"],
            "conditional_price": rec.get("conditional_price"),
            "conditional_discount_rate": rec.get("conditional_discount_rate"),
            "discount_rate": rec["discount_rate"],
            "discount_condition": rec.get("discount_condition"),
            "image_url": rec["image_url"],
            "image_license_status": "permission_required" if rec["image_url"] else "unverified",
            "musinsa_heart_display": rec["musinsa_heart_display"],
            "rating": rec["rating"],
            "review_count": rec["review_count"],
            "buy_button_enabled": rec["buy_button_enabled"],
            "sale_status": "on_sale",
            "price_check_status": rec.get("price_check_status", "verified"),
            "stock_check_status": rec["stock_check_status"],
            "last_price_verified_at": rec["checked_at"],
            "last_stock_verified_at": rec["checked_at"],
            "first_listed_at": rec["checked_at"],
            "checked_precision": "minute",
            "freshness": "today",
            "is_new": True,
            "labels": rec["labels"],
            "note": rec["note"],
            "evidence_screenshot": check_screenshot(rec.get("screenshot")),
            "data_source": "musinsa_browser_option_panel",
            "raw_source_note": f"{rec['source_section']} · {rec['checked_at']} KST 브라우저 옵션창 직접 확인",
            "sort_order": order_start + i,
            "relisted_at": None,
        })
        if rec.get("list_sale_price") is not None:
            it["list_sale_price"] = rec["list_sale_price"]
            it["raw_discount_rate_field"] = rec.get("raw_discount_rate_field")
        if rec.get("is_restock_confirmed") is not None:
            it["is_restock_confirmed"] = rec["is_restock_confirmed"]
        if rec.get("restock_review_required"):
            it["restock_review_required"] = True
        if rec.get("verified_row"):
            it["event_reference"] = {"name": EVENT_990["name"], "source_url": EVENT_990["source_url"],
                                     "period_start": EVENT_990["period_start"], "period_end": EVENT_990["period_end"],
                                     "early_end_on_sellout": True, "checked_at": EVENT_990["checked_at"]}
            it["event_screenshot"] = check_screenshot(rec.get("event_screenshot"))
            if rec.get("rechecked_at"):
                it["rechecked_at"] = rec["rechecked_at"]
            if rec.get("option_summary_text"):
                it["option_summary_text"] = rec["option_summary_text"]
            it["groups"] = ["conditional"]
            it["sku"] = rec.get("sku")
            # 조건부 상품은 가격(이벤트 조건)만 확인했고 옵션창 사이즈별 재고는 열지 않았으므로
            # 재고 확인 시각을 남기지 않는다(미확인 상태에 확인 시각을 쓰지 않는다).
            it["last_stock_verified_at"] = None
            it["first_listed_at"] = rec["checked_at"]
            items.append(it)
            continue

        # 옵션 검증 상품 → variants / 사이즈 요약 계산
        variants = [dict(v) for v in rec["options"]]
        available = [v["size"] for v in variants if v["status"] == "available"]
        sold_out = [v["size"] for v in variants if v["status"] == "sold_out"]
        all_sizes = [v["size"] for v in variants]
        it["variants"] = variants
        it["all_sizes"] = all_sizes
        it["available_sizes"] = available
        it["sold_out_sizes"] = sold_out
        it["options_available"] = available
        it["options_sold_out"] = sold_out
        it["option_summary_text"] = option_summary(variants)
        it["largest_size_only"] = largest_only(available, all_sizes)
        it["groups"] = ["ultra_deal"]
        it["is_restock"] = rec.get("is_restock", False)
        items.append(it)
    return items


def build_candidate_items(cand, skip_ids, order_start):
    """12-25 KST 옵션 재고 검증 후보(28개) 중 당일 재검증된 5개를 뺀 나머지."""
    items = []
    order = order_start
    for c in cand["items"]:
        gid = str(c["id"])
        if gid in skip_ids:
            continue
        it = base_item(gid)
        sold_out_entries = c.get("sizesSoldOut") or []

        def is_other_variant_note(s):
            # 다른 색상/시즌 등 '사이즈가 아닌 옵션' 메모인지 판별 (예: '그레이·23FW·24SS·23SS·25SS 외', '네이비')
            if any(k in s for k in ("컬러", "시즌", "등", "외", "FW", "SS")):
                return True
            ascii_sizes = re.findall(r"(?:XS|S|M|L|XL|2XL|3XL|\d{2,3})", s)
            return len(ascii_sizes) == 0

        sold_sizes = [s for s in sold_out_entries if not is_other_variant_note(s)]
        other_notes = [s for s in sold_out_entries if is_other_variant_note(s)]
        limited = len(sold_sizes) > 0

        variants = []
        avail_labels = []
        for lbl in c.get("sizesInStock") or []:
            avail_labels.append(lbl)
            variants.append({
                "option_label": lbl,
                "color": None,
                "size": lbl if SIZE_ONLY.match(lbl) else None,
                "status": "available",
                "remaining_count": None,
                "restock_notice": None,
                "delivery_note": None,
                "note": None,
            })
        for lbl in sold_sizes:
            variants.append({
                "option_label": lbl,
                "color": None,
                "size": lbl if SIZE_ONLY.match(lbl) else None,
                "status": "sold_out",
                "remaining_count": None,
                "restock_notice": None,
                "delivery_note": None,
                "note": None,
            })

        cat = c.get("category") or ""
        if any(k in cat for k in ("부츠", "워커", "스니커즈", "신발")):
            cgroup = "shoes"
        elif any(k in cat for k in ("재킷", "코트", "패딩", "아우터", "블루종", "MA-1", "무스탕", "스타디움", "등산")):
            cgroup = "clothing"
        else:
            cgroup = "other"

        it.update({
            "brand": c["brand"],
            "name": c["name"],
            "gender": "unknown",          # 후보 데이터에 성별 미기록
            "category": cat,
            "category_group": cgroup,
            "normal_price": c["original"],
            "sale_price": c["price"],
            "discount_rate": c["discount"],
            "image_url": c.get("image"),
            "image_license_status": "permission_required" if c.get("image") else "unverified",
            "rating": c.get("rating"),
            "review_count": c.get("reviews"),
            "public_sales_display": None if c.get("cumSales") == "미확인" else c.get("cumSales"),
            "views_display": None if c.get("views") == "미확인" else c.get("views"),
            "buy_button_enabled": None,   # 12-25 후보 데이터에 버튼 상태 미기록
            "sale_status": "on_sale",
            "price_check_status": "verified",
            "stock_check_status": V_LIMITED if limited else V_AVAILABLE,
            "last_price_verified_at": PREV_DAY,
            "last_stock_verified_at": PREV_DAY,
            "first_listed_at": PREV_DAY,
            "checked_precision": "date",
            "freshness": "previous_day",
            "is_new": False,
            "labels": c.get("labels") or [],
            "groups": ["ultra_deal"],
            "variants": variants,
            "options_available": avail_labels,
            "options_sold_out": sold_sizes,
            "option_summary_text": " · ".join(avail_labels) + (" · " + " · ".join(sold_sizes) + " 품절" if sold_sizes else ""),
            "data_source": "musinsa_plp_api_2026-12-25",
            "raw_source_note": f"downloads/highprice-winter/candidates.json rank {c['rank']} · 2026-12-25 KST 재고 검증값(당일 재확인 전)",
            "note": (c.get("stockNote") or "") + ((" · 기타 옵션 메모: " + ", ".join(other_notes)) if other_notes else ""),
            "season": c.get("season"),
            "outlet": c.get("outlet"),
            "stock_caution": c.get("stockCaution"),
            "soon_out_of_stock": c.get("soonOutOfStock"),
            "candidate_rank_2026_12_25": c["rank"],
            "sort_order": order,
        })
        order += 1
        items.append(it)
    return items


def select_ranking(rank_items, exclude_ids, target=20, price_max=50000):
    selected, skipped, duplicates = [], [], []
    le_count = sum(1 for r in rank_items if r["price"] <= price_max)
    for r in rank_items:
        gid = str(r["id"])
        if r["price"] > price_max:
            continue
        if r.get("soldOut"):
            skipped.append({"rank": r["rank"], "id": gid, "reason": "sold_out_listing"})
            continue
        if gid in exclude_ids:
            duplicates.append({"rank": r["rank"], "id": gid, "reason": "duplicate_with_other_group"})
            continue
        if "상품권" in (r.get("brand") or "") or "상품권" in (r.get("name") or ""):
            skipped.append({"rank": r["rank"], "id": gid, "brand": r.get("brand"), "name": r.get("name"),
                            "reason": "not_a_product_gift_certificate"})
            continue
        selected.append(r)
        if len(selected) >= target:
            break
    return selected, skipped, duplicates, le_count


def build_ranking_item(r, order):
    gid = str(r["id"])
    it = base_item(gid)
    add = r.get("add") or []
    viewers = parse_people(add, "보는 중")
    buyers = parse_people(add, "구매 중")
    interest = round(buyers / viewers * 100, 2) if (viewers and buyers is not None) else None
    sales_label = None
    for lb in r.get("labels") or []:
        if lb.startswith("판매 "):
            sales_label = lb
    it.update({
        "brand": r["brand"],
        "name": r["name"],
        "gender": "unknown",          # 랭킹 파싱본에 성별·카테고리 없음
        "category": None,
        "category_group": "unknown",
        "normal_price": None,         # 랭킹 응답에 정상가 없음
        "sale_price": r["price"],
        "discount_rate": r.get("disc"),
        "image_url": None,            # 랭킹 파싱본에 이미지 URL 없음 → 지어내지 않음
        "image_license_status": "unverified",
        "rating": None,               # 랭킹 파싱본에 별점·상품평·하트 없음
        "review_count": None,
        "public_sales_display": sales_label.replace("판매 ", "") if sales_label else None,
        "views_now": viewers,
        "buyers_now": buyers,
        "purchase_interest": interest,
        "ranking_rank": r["rank"],
        "ranking_checked_at": RANK_CHECKED_AT,
        "buy_button_enabled": None,
        "sale_status": "on_sale",     # 랭킹 응답 isSoldOut=false (판매 종료 표시 없음)
        "price_check_status": "verified",
        "stock_check_status": "unverified_pending",  # 옵션창 미확인
        "last_price_verified_at": RANK_CHECKED_AT,
        "last_stock_verified_at": None,
        "first_listed_at": RANK_CHECKED_AT,
        "checked_precision": "minute",
        "freshness": "today",
        "is_new": True,
        "labels": r.get("labels") or [],
        "groups": ["ranking_under_50k"],
        "data_source": "musinsa_ranking_api_199",
        "raw_source_note": f"rank_199_000_all_parsed.json rank {r['rank']} · updatedAt 2026-12-26 08:14:56 KST",
        "note": "랭킹 응답 기준 순위·판매가·할인율만 확인. 옵션창(사이즈별 재고) 미확인 → 구매 가능 단정 안 함.",
        "watchers_display": [a for a in add if "보는 중" in a or "구매 중" in a],
        "sort_order": order,
    })
    return it


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------
def main():
    for p in (FEASIBILITY, RANK_JSON, CAND_JSON):
        if not p.exists():
            raise SystemExit(f"[seed] 입력 파일 없음: {p}")
    feas_text = FEASIBILITY.read_text(encoding="utf-8")
    rank_items = json.loads(RANK_JSON.read_text(encoding="utf-8"))
    cand = json.loads(CAND_JSON.read_text(encoding="utf-8"))

    if not isinstance(rank_items, list) or len(rank_items) != 203:
        raise SystemExit(f"[seed] 랭킹 파싱본 203개가 아님: {len(rank_items)}")

    # 1) 당일(12/26 08:39~08:53) 검증 7개 + 조건부 2개
    today_items = build_verified_today(feas_text, order_start=1)
    ultra_today = [it for it in today_items if "ultra_deal" in it["groups"]]
    conditional = [it for it in today_items if "conditional" in it["groups"]]

    # 2) 12/25 후보 28개 중 당일 재검증된 5개 제외 → 23개
    verified_ids = {it["goods_no"] for it in today_items}
    cand_items = build_candidate_items(cand, verified_ids, order_start=1 + len(ultra_today))
    ultra = ultra_today + cand_items
    for i, it in enumerate(ultra, start=1):
        it["sort_order"] = i

    # 5568780 은 08:14 랭킹 3위(121명 보는 중) — 실제 랭킹 파싱본에서 교차 확인해 붙임
    rank_by_id = {str(r["id"]): r for r in rank_items}
    for it in ultra:
        r = rank_by_id.get(it["goods_no"])
        if r is not None:
            add = r.get("add") or []
            it["ranking_rank"] = r["rank"]
            it["ranking_checked_at"] = RANK_CHECKED_AT
            it["views_now"] = parse_people(add, "보는 중")
            it["buyers_now"] = parse_people(add, "구매 중")
            it["watchers_display"] = [a for a in add if "보는 중" in a or "구매 중" in a]
            if it["views_now"] and it["buyers_now"] is not None:
                it["purchase_interest"] = round(it["buyers_now"] / it["views_now"] * 100, 2)

    # 3) 5만원 이하 인기 랭킹 20개 (다른 그룹과 중복 제외)
    exclude_ids = set(verified_ids)
    selected, skipped, duplicates, le_count = select_ranking(rank_items, exclude_ids, target=20)
    if len(selected) != 20:
        raise SystemExit(f"[seed] 5만원 이하 랭킹 20개 확보 실패: {len(selected)}")
    rank_out = []
    for i, r in enumerate(selected, start=1):
        it = build_ranking_item(r, order=len(ultra) + len(conditional) + i)
        it["group_rank"] = i
        rank_out.append(it)

    # 4) 구매 인기 상품: 08:14 기준 '보는 중 1,000명 이상' + 두 수치 모두 확인 = 0개
    popular = [it for it in (ultra + rank_out)
               if (it.get("views_now") or 0) >= 1000 and it.get("buyers_now") is not None]
    if popular:
        raise SystemExit("[seed] 08:14 데이터에서 구매 인기 기준 충족 상품이 0개가 아님 — 원본 재확인 필요")

    # 조건부 상품 정렬번호
    for i, it in enumerate(conditional):
        it["sort_order"] = len(ultra) + 1 + i

    published = ultra + conditional + rank_out
    ids = [it["id"] for it in published]
    assert len(ids) == len(set(ids)), "중복 상품 ID"
    for it in rank_out:
        assert it["sale_price"] <= 50000
        assert it["stock_check_status"] == "unverified_pending"

    excluded_items = []
    for e in cand.get("unverifiedExcluded") or []:
        excluded_items.append({
            "source_type": "musinsa",
            "external_id": str(e["id"]),
            "goods_no": str(e["id"]),
            "brand": e.get("brand"),
            "name": e.get("name"),
            "sale_price": e.get("price"),
            "discount_rate": e.get("discount"),
            "rating": e.get("rating"),
            "review_count": e.get("reviews"),
            "exclude_reason": "unverified_blocked",
            "exclude_reason_text": e.get("reason"),
            "data_source": "downloads/highprice-winter/candidates.json unverifiedExcluded",
            "groups": [],
            "is_visible": False,
        })

    counts = {
        "ultra_deal": len(ultra),
        "purchase_popular": len(popular),
        "ranking_under_50k": len(rank_out),
        "conditional": len(conditional),
        "published_total": len(published),
        "verified_stock_today": len(ultra_today),
        "verified_stock_previous_day": len(cand_items),
        "unverified_stock": sum(1 for it in published if it["stock_check_status"].startswith("unverified")),
        "verified_available": sum(1 for it in published if it["stock_check_status"] == V_AVAILABLE),
        "verified_limited": sum(1 for it in published if it["stock_check_status"] == V_LIMITED),
        "conditional_only": sum(1 for it in published if it["price_check_status"] == "conditional_only"),
        "price_verified": sum(1 for it in published if it["price_check_status"] == "verified"),
        "excluded_unverified": len(excluded_items),
    }

    # 검증: 허구 값이 없는지 — 12/25 후보·랭킹에서 온 값은 원본과 대조
    cand_by_id = {str(c["id"]): c for c in cand["items"]}
    for it in cand_items:
        src = cand_by_id[it["goods_no"]]
        assert it["sale_price"] == src["price"] and it["normal_price"] == src["original"]
        assert it["discount_rate"] == src["discount"]
    for it in rank_out:
        src = rank_by_id[it["goods_no"]]
        assert it["sale_price"] == src["price"] and it["ranking_rank"] == src["rank"]

    catalog = {
        "meta": {
            "site_name": "오늘의 득템",
            "site_name_en": "Daily Deal",
            "tagline": "매일 발견하는 브랜드 초특가",
            "site_url": "https://dailydeal.kro.kr/",
            "prototype": True,
            "prototype_notice": "2단계 로컬 설계·프로토타입입니다. 실제 배포·DB 연결 전이며, 표시된 상품은 실제 무신사에서 확인된 데이터만 담았습니다.",
            "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
            "data_as_of": DATA_AS_OF,
            "rank_checked_at": RANK_CHECKED_AT,
            "run_status": "partial",
            "run_status_label": "부분 갱신(partial)",
            "run_status_reason": "초특가 7개는 2026-12-26 08:39~08:53 옵션창 직접 검증, 나머지 23개는 2026-12-25 확인값(당일 재확인 전). 구매 인기 상품은 08:14 기준 기준 충족 0개(수집 실패 아님). 5만원 이하 랭킹 20개는 가격·순위만 검증, 재고 미확인.",
            "last_success_at": "2026-12-26T08:53:00+09:00",
            "last_price_verified_at": RANK_CHECKED_AT,
            "last_stock_verified_at": "2026-12-26T08:53:00+09:00",
            "unverified_stock_count": counts["unverified_stock"],
            "counts": counts,
            "sources": [
                "work/dailydeal-v2-phase1/feasibility.md (2026-12-26 08:38~08:53 KST 브라우저 옵션창 직접 확인)",
                "work/dailydeal-v2-phase1/raw/rank_199_000_all_parsed.json (2026-12-26 08:14:56 KST 전체 랭킹 1~203위)",
                "downloads/highprice-winter/candidates.json (2026-12-25 KST 옵션 재고 검증 고단가 아우터 28개 + 미확인 제외 3개)",
            ],
            "disclaimer": "가격·재고·순위는 확인 시각 기준 값이며 실시간으로 변동됩니다. '미확인'으로 표시된 항목은 확인하지 않은 값입니다.",
            "image_license_note": "상품 이미지는 무신사 CDN(image.msscdn.net) URL이며, 무신사 통합약관 제44조②·큐레이터 약관상 영리 이용 사전 승낙이 확인되지 않았습니다(image_license_status=permission_required). 그래서 프로토타입은 승인 전까지 실제 이미지를 표시하지 않고 대체 이미지를 사용하며, 운영자가 '이미지 미리보기'를 켤 때만 로컬 확인용으로 참조합니다.",
            "affiliate_disclosure": "이 사이트는 무신사 큐레이터 등 제휴 마케팅 프로그램을 통해 상품을 소개할 수 있으며, 구매 시 일정 수수료를 받을 수 있습니다. 제휴 승인 전에는 제휴 링크를 적용하지 않고 일반 상품 링크만 연결합니다.",
            "affiliate_active": False,
            "data_quality_notes": [
                "하트 수는 무신사 화면 표시값(예: 9.5천)만 확인되어 정확한 정수는 null 입니다.",
                "12/26 08:14 랭킹 파싱본에는 정상가·별점·상품평·하트 수·이미지 URL·성별·카테고리가 없어 모두 null/미확인입니다.",
                "12/25 후보 23개는 성별·하트 수·남은 수량이 미확인이며, 재고는 12/25 확인값입니다.",
            ],
        },
        "settings": {
            "schedule": {"primary_kst": "03:00", "popular_kst": "20:30", "report_kst": "08:00"},
            "ultra_deal": {"target_min": 20, "target_max": 40, "discount_priority": 70,
                           "price_priority_max": 10000, "heart_priority_min": 1000, "rating_priority_min": 4.5},
            "purchase_popular": {"viewers_min": 1000, "target_max": 20,
                                 "formula": "buyers_now / viewers_now * 100",
                                 "wording_note": "구매 관심도 = 구매 중인 사람 수 ÷ 보고 있는 사람 수 × 100. 실제 결제 전환율이나 실제 판매량이 아님."},
            "ranking_under_50k": {"price_max": 50000, "target": 20},
            "freshness": {"today": "2026-12-26 (KST) 당일 확인", "previous_day": "전일(2026-12-25) 확인 — 당일 재확인 전",
                          "stale_days": 2, "stale_rule": "확인일이 데이터 기준일보다 2일 이상 지나면 stale(배너 표시)"},
            "image_display_mode": "placeholder_until_approved",
            "conditional_terms_url": EVENT_990["source_url"],
            "conditional_event": EVENT_990,
            "filter_options": {
                "price_caps": [5000, 10000, 15000, 20000, 30000, 50000],
                "discount_min": [70, 80, 90],
                "sorts": ["recommended", "price_asc", "discount_desc", "heart_desc", "rating_desc",
                          "review_desc", "new_desc", "interest_desc", "ranking_asc"],
            },
            "last_run": {"status": "partial", "finished_at": "2026-12-26T08:53:00+09:00",
                         "unverified_stock_count": counts["unverified_stock"]},
        },
        "groups": {
            "ultra_deal": {
                "key": "ultra_deal", "title": "초특가 상품", "anchor": "ultra-deal",
                "description": "무신사 아울렛·할인 상품 중 가격 경쟁력과 인기도를 확인한 상품 (목표 20~40개). 당일 옵션창 확인 7개 + 전일 확인 23개.",
                "item_ids": [it["id"] for it in ultra], "count": len(ultra),
                "badge_counts": {"today_verified": len(ultra_today), "previous_day": len(cand_items)},
            },
            "purchase_popular": {
                "key": "purchase_popular", "title": "구매 인기 상품", "anchor": "purchase-popular",
                "description": "무신사 공개 랭킹에서 '보는 중 1,000명 이상'이며 '보는 중·구매 중' 수치가 모두 확인된 상품을 구매 관심도 순으로 정렬 (최대 20개).",
                "item_ids": [], "count": 0,
                "empty_message": "2026-12-26 08:14 KST 실측 0개 — 전체 203개 중 '보는 중 1,000명 이상' 상품이 없었고(최대 867명·10위), '구매 중' 표시는 3개뿐이었습니다. 오전 시간대에는 기준 충족 상품이 0개일 수 있어 저녁(20:45 전일 실측 9개) 수집 시각을 추가할 예정입니다. 임의로 상품을 채우지 않았습니다.",
                "measured": {"checked_at": RANK_CHECKED_AT, "total_ranked": 203, "viewers_shown": 113,
                             "buyers_shown": 3, "both_shown": 3, "viewers_ge_1000": 0, "max_viewers": 867,
                             "prev_evening_2026_12_25_2045": {"scope": "1페이지 101개", "viewers_ge_1000": 9}},
            },
            "ranking_under_50k": {
                "key": "ranking_under_50k", "title": "5만원 이하 무신사 인기 랭킹", "anchor": "ranking-under-50k",
                "description": "무신사 공식 전체 랭킹(성별 전체·카테고리 전체)에서 일반 판매가 50,000원 이하 상품 20개를 순위 순서대로 선정. 실제 랭킹 순위를 그대로 표시하며, 옵션창 재고는 미확인입니다.",
                "item_ids": [it["id"] for it in rank_out], "count": len(rank_out),
                "ranking_checked_at": RANK_CHECKED_AT,
            },
            "conditional": {
                "key": "conditional", "title": "조건부 할인 상품 (대상 고객 한정)", "anchor": "conditional",
                "description": "공식 행사 조건과 유효기간이 확인된 조건부 할인 상품입니다. 일반 판매가와 조건부 가격을 분리해 표시하며, 조건을 충족하는 고객에게만 해당 가격이 적용됩니다.",
                "item_ids": [it["id"] for it in conditional], "count": len(conditional),
                "event": EVENT_990,
            },
        },
        "selection_audit": {
            "ranking_under_50k": {
                "source_rank_total": len(rank_items),
                "le_50000_count": le_count,
                "selected_count": len(rank_out),
                "skipped_non_product": skipped,
                "duplicates_skipped": duplicates,
                "rule": "랭킹 1위부터 순서대로: 50,000원 초과 건너뜀 → 명시적 품절/판매종료 제외 → 기존 두 그룹 ID 중복 제외 → 20개 확보. 최소 할인율·하트 기준 미적용. 순위 임의 변경 없음.",
            },
            "excluded_unverified": excluded_items,
            "blocked_product_ids": [],
        },
        "items": published,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print("[seed] wrote", OUT_PATH)
    print("[seed] counts:", json.dumps(counts, ensure_ascii=False))
    print("[seed] group counts:",
          {k: catalog["groups"][k]["count"] for k in catalog["groups"]})
    print("[seed] skipped non-product:", [(s["rank"], s["id"]) for s in skipped])
    return 0


if __name__ == "__main__":
    sys.exit(main())
