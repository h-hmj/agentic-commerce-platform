"""In-process multi-turn conversation demo over the existing workflow service."""

from __future__ import annotations

import asyncio
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from agentic_commerce_platform.domain.conversation_models import (
    ConversationCreateRequest,
    ConversationCreateResponse,
    ConversationIntent,
    ConversationMessage,
    ConversationResponse,
    ConversationTurnResponse,
)
from agentic_commerce_platform.domain.models import (
    RecommendationContext,
    RecommendationRequest,
)
from agentic_commerce_platform.orchestration.models import WorkflowRecommendationResponse
from agentic_commerce_platform.services.conversation_intent_service import (
    ConversationIntentService,
)
from agentic_commerce_platform.services.workflow_service import WorkflowService

__all__ = ["ConversationService"]

_PRICE_MAX = re.compile(r"(?:预算|不超过|最多|最高|低于|小于)\D{0,6}(\d+(?:\.\d+)?)")
_PRICE_MAX_SUFFIX = re.compile(r"(\d+(?:\.\d+)?)\s*(?:元|块)?\s*(?:以内|以下)")
_PRICE_MIN = re.compile(r"(?:至少|不低于|最低)\D{0,6}(\d+(?:\.\d+)?)")
_CHEAPER = re.compile(r"便宜|降价|低一点|再低")
_IN_STOCK = re.compile(r"只看有货|有货的|现货|库存充足")
_CLEAR_PRICE = re.compile(r"清空价格|不限价格|取消价格|价格不限")
_RERUN = re.compile(r"换一批|重新推荐|再看看|刷新推荐")


@dataclass
class _Conversation:
    conversation_id: str
    user_id: str
    created_at: datetime
    query: str = ""
    category: str | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    num_items: int = 3
    hitl_demo: bool = False
    messages: list[ConversationMessage] = field(default_factory=list)
    last_prices: list[Decimal] = field(default_factory=list)


class ConversationService:
    """Store short-lived conversation context and run real workflows.

    Session state is process-local by design for the demo. The workflow,
    approvals, Trace, and tool execution remain the existing backend services.
    """

    def __init__(
        self,
        workflow_service: WorkflowService,
        *,
        intent_service: ConversationIntentService | None = None,
    ) -> None:
        self._workflow = workflow_service
        self._intent_service = intent_service
        self._conversations: dict[str, _Conversation] = {}
        self._lock = asyncio.Lock()

    async def create(
        self,
        payload: ConversationCreateRequest,
    ) -> ConversationCreateResponse:
        conversation_id = f"conv-{secrets.token_hex(8)}"
        session = _Conversation(
            conversation_id=conversation_id,
            user_id=payload.user_id,
            created_at=datetime.now(UTC),
            query=payload.query.strip(),
            category=payload.category.strip() if payload.category else None,
            min_price=(
                Decimal(str(payload.min_price)) if payload.min_price is not None else None
            ),
            max_price=(
                Decimal(str(payload.max_price)) if payload.max_price is not None else None
            ),
            num_items=payload.num_items,
            hitl_demo=payload.hitl_demo,
        )
        async with self._lock:
            self._conversations[conversation_id] = session
        return ConversationCreateResponse(
            conversation_id=conversation_id,
            user_id=session.user_id,
            created_at=session.created_at,
        )

    def get(self, conversation_id: str) -> ConversationResponse | None:
        session = self._conversations.get(conversation_id)
        return self._response(session) if session else None

    async def send_message(
        self,
        conversation_id: str,
        message: str,
    ) -> ConversationTurnResponse:
        async with self._lock:
            session = self._conversations.get(conversation_id)
            if session is None:
                raise KeyError(conversation_id)
            return await self._send_locked(session, message)

    async def _send_locked(
        self,
        session: _Conversation,
        message: str,
    ) -> ConversationTurnResponse:
        text = message.strip()
        intent_source = "rule"
        llm_intent: ConversationIntent | None = None
        if self._intent_service is not None:
            llm_intent = await self._intent_service.parse(
                text,
                current_query=session.query,
                category=session.category,
                min_price=session.min_price,
                max_price=session.max_price,
                has_messages=bool(session.messages),
            )
        if llm_intent is not None:
            intent = self._apply_intent(session, llm_intent, text)
            intent_source = "llm"
        elif not session.messages and not session.query:
            # The first turn is a query; retain price/category filters configured
            # when the conversation was created.
            session.query = text
            intent = "query"
        else:
            intent = self._apply_message(session, text)
        session.messages.append(ConversationMessage(role="user", content=text))
        if not session.query:
            session.query = text
            intent = "query"

        result = await self._workflow.recommend(
            RecommendationRequest(
                user_id=session.user_id,
                num_items=session.num_items,
                context=RecommendationContext(
                    keywords=[session.query],
                    category=session.category,
                    min_price=session.min_price,
                    max_price=session.max_price,
                    demo_high_risk=session.hitl_demo,
                ),
            ),
            request_id=f"conv-{secrets.token_hex(8)}",
        )
        session.last_prices = [Decimal(product.price) for product in result.products]
        assistant = self._assistant_message(session, result, intent)
        session.messages.append(
            ConversationMessage(
                role="assistant",
                content=assistant,
                workflow_id=result.request_id,
            )
        )
        return ConversationTurnResponse(
            conversation_id=session.conversation_id,
            turn_index=len(session.messages) // 2,
            assistant_message=assistant,
            query=session.query,
            intent=intent,
            intent_source=intent_source,
            context={
                "category": session.category,
                "min_price": float(session.min_price) if session.min_price is not None else None,
                "max_price": float(session.max_price) if session.max_price is not None else None,
            },
            workflow=result,
        )

    @staticmethod
    def _apply_intent(
        session: _Conversation,
        intent: ConversationIntent,
        text: str,
    ) -> str:
        """Apply a validated LLM intent; it can change context, never products."""
        if intent.intent == "clear_price":
            session.min_price = None
            session.max_price = None
            return "clear_price"
        if intent.intent == "max_price" and intent.max_price is not None:
            session.max_price = intent.max_price
            if session.min_price is not None and session.min_price > session.max_price:
                session.min_price = None
            return "max_price"
        if intent.intent == "min_price" and intent.min_price is not None:
            session.min_price = intent.min_price
            if session.max_price is not None and session.min_price > session.max_price:
                session.max_price = None
            return "min_price"
        if intent.intent == "cheaper":
            if intent.max_price is not None:
                session.max_price = intent.max_price
            else:
                base = session.max_price
                if base is None and session.last_prices:
                    base = max(session.last_prices)
                if base is not None:
                    session.max_price = (base * Decimal("0.9")).quantize(Decimal("0.01"))
            if (
                session.max_price is not None
                and session.min_price is not None
                and session.min_price > session.max_price
            ):
                session.min_price = None
            return "cheaper"
        if intent.intent == "in_stock":
            return "in_stock"
        if intent.intent == "rerun":
            return "rerun"

        session.query = (intent.query or text).strip()
        if intent.category:
            session.category = intent.category.strip() or None
        if intent.min_price is not None:
            session.min_price = intent.min_price
        if intent.max_price is not None:
            session.max_price = intent.max_price
        if session.messages and intent.min_price is None and intent.max_price is None:
            session.min_price = None
            session.max_price = None
        if (
            session.min_price is not None
            and session.max_price is not None
            and session.min_price > session.max_price
        ):
            session.min_price = None
        return "query"

    @staticmethod
    def _apply_message(session: _Conversation, text: str) -> str:
        """Apply deterministic follow-up intents while keeping facts in rules."""
        if _CLEAR_PRICE.search(text):
            session.min_price = None
            session.max_price = None
            return "clear_price"
        max_match = _PRICE_MAX.search(text) or _PRICE_MAX_SUFFIX.search(text)
        min_match = _PRICE_MIN.search(text)
        if max_match:
            session.max_price = Decimal(max_match.group(1))
            if session.min_price is not None and session.min_price > session.max_price:
                session.min_price = None
            return "max_price"
        if min_match:
            session.min_price = Decimal(min_match.group(1))
            if session.max_price is not None and session.min_price > session.max_price:
                session.max_price = None
            return "min_price"
        if _CHEAPER.search(text):
            base = session.max_price
            if base is None and session.last_prices:
                base = max(session.last_prices)
            if base is not None:
                session.max_price = (base * Decimal("0.9")).quantize(Decimal("0.01"))
                if session.min_price is not None and session.min_price > session.max_price:
                    session.min_price = None
            return "cheaper"
        if _IN_STOCK.search(text):
            return "in_stock"
        if _RERUN.search(text):
            return "rerun"
        session.query = text
        if session.messages:
            # A later, explicitly new shopping request starts without old price
            # constraints. The first turn keeps the filters configured at create.
            session.min_price = None
            session.max_price = None
        return "query"

    @staticmethod
    def _assistant_message(
        session: _Conversation,
        result: WorkflowRecommendationResponse,
        intent: str,
    ) -> str:
        workflow_status = result.workflow_status
        workflow_status_value = getattr(workflow_status, "value", workflow_status)
        products = result.products
        if workflow_status_value == "pending_approval":
            return "这次结果需要人工审批，请先处理审批，再恢复工作流。"
        if not products:
            return f"没有找到符合条件的商品（当前查询：{session.query}）。可以放宽价格或换一个需求。"
        prefix = {
            "cheaper": (
                f"已把最高价调整为 {session.max_price} 元，并重新检索。"
                if session.max_price is not None
                else "当前没有可参考的价格，已重新检索。"
            ),
            "max_price": f"已把最高价设为 {session.max_price} 元，并重新检索。",
            "min_price": f"已把最低价设为 {session.min_price} 元，并重新检索。",
            "clear_price": "已清空价格条件，并重新检索。",
            "in_stock": "当前推荐默认只返回有货商品，已重新检查库存。",
            "rerun": "已重新检索当前需求。",
            "query": "已按新的需求重新检索。",
        }.get(intent, "")
        suffix = f"返回 {len(products)} 件商品。"
        return f"{prefix}{suffix}".strip()

    @staticmethod
    def _response(session: _Conversation) -> ConversationResponse:
        return ConversationResponse(
            conversation_id=session.conversation_id,
            user_id=session.user_id,
            created_at=session.created_at,
            query=session.query,
            category=session.category,
            min_price=float(session.min_price) if session.min_price is not None else None,
            max_price=float(session.max_price) if session.max_price is not None else None,
            num_items=session.num_items,
            hitl_demo=session.hitl_demo,
            messages=session.messages,
        )
