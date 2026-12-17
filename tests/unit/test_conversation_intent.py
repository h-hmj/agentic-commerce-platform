"""LLM structured intent parsing with strict validation and rule fallback."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.services.conversation_intent_service import (
    ConversationIntentService,
)


async def test_llm_intent_is_validated() -> None:
    provider = MockLLMProvider(
        response=json.dumps(
            {
                "intent": "max_price",
                "query": "适合学习的 Python 书籍",
                "category": "books",
                "min_price": None,
                "max_price": 100,
                "in_stock_only": False,
                "confidence": 0.93,
            },
            ensure_ascii=False,
        )
    )
    service = ConversationIntentService(provider)

    intent = await service.parse(
        "预算 100",
        current_query="适合学习的 Python 书籍",
        category=None,
        min_price=None,
        max_price=Decimal("300"),
        has_messages=True,
    )

    assert intent is not None
    assert intent.intent == "max_price"
    assert intent.max_price == Decimal("100")
    assert intent.confidence == pytest.approx(0.93)


async def test_null_optional_llm_fields_are_normalized() -> None:
    provider = MockLLMProvider(
        response=(
            '{"intent":"max_price","query":"Python 书籍",'
            '"max_price":100,"in_stock_only":null,"confidence":null}'
        )
    )
    service = ConversationIntentService(provider)

    intent = await service.parse(
        "预算 100",
        current_query="Python 书籍",
        category=None,
        min_price=None,
        max_price=Decimal("300"),
        has_messages=True,
    )

    assert intent is not None
    assert intent.in_stock_only is False
    assert intent.confidence == 0.0


async def test_fenced_json_is_accepted() -> None:
    provider = MockLLMProvider(
        response='```json\n{"intent": "cheaper", "max_price": 90, "confidence": 0.8}\n```'
    )
    service = ConversationIntentService(provider)

    intent = await service.parse(
        "再便宜一点",
        current_query="Python 书籍",
        category=None,
        min_price=None,
        max_price=Decimal("100"),
        has_messages=True,
    )

    assert intent is not None
    assert intent.intent == "cheaper"


async def test_invalid_or_incomplete_intent_returns_none() -> None:
    invalid = ConversationIntentService(MockLLMProvider(response="这不是 JSON"))
    missing_price = ConversationIntentService(
        MockLLMProvider(response='{"intent": "max_price"}')
    )

    assert (
        await invalid.parse(
            "预算 100",
            current_query="Python",
            category=None,
            min_price=None,
            max_price=None,
            has_messages=True,
        )
        is None
    )
    assert (
        await missing_price.parse(
            "预算 100",
            current_query="Python",
            category=None,
            min_price=None,
            max_price=None,
            has_messages=True,
        )
        is None
    )


async def test_llm_failure_returns_none_for_rule_fallback() -> None:
    service = ConversationIntentService(
        MockLLMProvider(fail=True, failure_message="intent provider unavailable")
    )

    intent = await service.parse(
        "再便宜一点",
        current_query="Python 书籍",
        category=None,
        min_price=None,
        max_price=Decimal("100"),
        has_messages=True,
    )

    assert intent is None
