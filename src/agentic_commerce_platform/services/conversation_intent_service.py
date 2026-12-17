"""LLM-assisted intent parsing with strict validation and deterministic fallback."""

from __future__ import annotations

import json
import logging
from decimal import Decimal

from pydantic import ValidationError

from agentic_commerce_platform.domain.conversation_models import ConversationIntent
from agentic_commerce_platform.domain.errors import ExternalServiceError
from agentic_commerce_platform.infrastructure.llm.base import LLMProvider

__all__ = ["ConversationIntentService"]

logger = logging.getLogger(__name__)

_INTENTS = ("query", "cheaper", "max_price", "min_price", "clear_price", "in_stock", "rerun")


class ConversationIntentService:
    """Ask the configured LLM for a structured intent, never product facts."""

    def __init__(self, llm_provider: LLMProvider) -> None:
        self._llm_provider = llm_provider

    async def parse(
        self,
        message: str,
        *,
        current_query: str,
        category: str | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        has_messages: bool,
    ) -> ConversationIntent | None:
        """Return a validated intent, or None so the caller uses rule fallback."""
        prompt = json.dumps(
            {
                "current_query": current_query,
                "category": category,
                "min_price": str(min_price) if min_price is not None else None,
                "max_price": str(max_price) if max_price is not None else None,
                "has_messages": has_messages,
                "user_message": message,
                "allowed_intents": list(_INTENTS),
            },
            ensure_ascii=False,
        )
        system_prompt = (
            "你是电商多轮会话的意图解析器。只输出一个严格 JSON 对象，不要 Markdown，"
            "不要解释，不要编造商品事实。允许的 intent：query, cheaper, max_price, "
            "min_price, clear_price, in_stock, rerun。字段只能是："
            "intent, query, category, min_price, max_price, in_stock_only, confidence。"
            "用户说“再便宜一点/便宜点”用 cheaper；说预算/不超过/最高价用 max_price；"
            "说至少/最低价用 min_price；清空价格用 clear_price；只看有货用 in_stock；"
            "换一批/重新推荐用 rerun；其他购物需求用 query 并把需求放入 query。"
            "价格只用数字；不能确定时使用 null 或回退。"
        )
        try:
            raw = await self._llm_provider.generate(
                prompt,
                system_prompt=system_prompt,
                metadata={
                    "agent": "conversation_intent",
                    "phase": "phase-8",
                    "has_messages": has_messages,
                },
            )
        except ExternalServiceError as exc:
            logger.warning(
                "conversation_intent_llm_failed: %s",
                exc,
                extra={"agent_name": "conversation_intent"},
            )
            return None
        except Exception as exc:
            logger.warning(
                "conversation_intent_llm_unexpected: %s",
                type(exc).__name__,
                extra={"agent_name": "conversation_intent"},
            )
            return None

        try:
            payload = self._extract_json(raw)
            intent = ConversationIntent.model_validate(payload)
        except (ValueError, TypeError, ValidationError) as exc:
            logger.warning(
                "conversation_intent_invalid: %s",
                type(exc).__name__,
                extra={"agent_name": "conversation_intent"},
            )
            return None

        if intent.intent == "max_price" and intent.max_price is None:
            return None
        if intent.intent == "min_price" and intent.min_price is None:
            return None
        if intent.intent == "query" and not (intent.query or "").strip():
            # The caller may still use the user text, but only if the LLM
            # explicitly classified this as a query.
            return intent
        return intent

    @staticmethod
    def _extract_json(raw: str) -> dict[str, object]:
        """Extract one JSON object from plain text or a fenced model response."""
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("No JSON object found in LLM response.")
        parsed = json.loads(text[start : end + 1])
        if not isinstance(parsed, dict):
            raise TypeError("LLM intent must be a JSON object.")
        return parsed
