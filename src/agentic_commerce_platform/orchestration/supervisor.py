"""Supervisor orchestration for the phase-three LangGraph workflow."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agentic_commerce_platform.agents.catalog_agent import CatalogAgent
from agentic_commerce_platform.agents.inventory_agent import InventoryAgent
from agentic_commerce_platform.agents.marketing_agent import MarketingAgent
from agentic_commerce_platform.agents.profile_agent import UserProfileAgent
from agentic_commerce_platform.agents.recommendation_agent import RecommendationAgent
from agentic_commerce_platform.domain.enums import (
    DataSource,
    RecommendationStatus,
    WorkflowStatus,
)
from agentic_commerce_platform.domain.models import RecommendationRequest
from agentic_commerce_platform.domain.phase6_models import (
    ApprovalStatus,
    RiskAssessment,
    RiskCode,
)
from agentic_commerce_platform.domain.ports import (
    CatalogRepository,
    InventoryRepository,
    UserBehaviorRepository,
)
from agentic_commerce_platform.infrastructure.llm.base import LLMProvider
from agentic_commerce_platform.infrastructure.observability.logging import (
    request_log_context,
)
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.orchestration.graph import (
    build_hitl_recommendation_graph,
    build_recommendation_graph,
)
from agentic_commerce_platform.orchestration.models import (
    WorkflowRecommendationResponse,
)
from agentic_commerce_platform.orchestration.nodes import WorkflowNodes
from agentic_commerce_platform.orchestration.state import (
    RecommendationWorkflowState,
    build_initial_workflow_state,
    merge_unique_strings,
)
from agentic_commerce_platform.settings import Settings

if TYPE_CHECKING:
    from agentic_commerce_platform.services.approval_service import ApprovalService

__all__ = ["SupervisorOrchestrator", "WorkflowRepositories"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkflowRepositories:
    """Repository dependencies injected into the workflow composition.

    The repositories are bound to the injected agents. Keeping them in the
    supervisor's explicit dependency bundle makes the data source replaceable and
    auditable without allowing agents or nodes to create hidden clients.
    """

    user_behavior: UserBehaviorRepository
    catalog: CatalogRepository
    inventory: InventoryRepository


class SupervisorOrchestrator:
    """Coordinate the LangGraph workflow without owning business rules.

    The supervisor receives five concrete agents and their repository/provider
    dependencies, builds the graph from injected node agents, executes it, and
    converts the final typed state into a public response. It does not implement
    profiling, catalog search, ranking, inventory, or copywriting rules.
    """

    def __init__(
        self,
        *,
        profile_agent: UserProfileAgent,
        catalog_agent: CatalogAgent,
        recommendation_agent: RecommendationAgent,
        inventory_agent: InventoryAgent,
        marketing_agent: MarketingAgent,
        repositories: WorkflowRepositories,
        llm_provider: LLMProvider,
        settings: Settings,
        logger_instance: logging.Logger | None = None,
        approval_service: ApprovalService | None = None,
        trace_recorder: TraceRecorder | None = None,
    ) -> None:
        """Initialize the supervisor and compile its graph from injected agents."""
        self._profile_agent = profile_agent
        self._catalog_agent = catalog_agent
        self._recommendation_agent = recommendation_agent
        self._inventory_agent = inventory_agent
        self._marketing_agent = marketing_agent
        self._repositories = repositories
        self._llm_provider = llm_provider
        self._settings = settings
        self._logger = logger_instance or logger
        self._trace_recorder = trace_recorder
        from agentic_commerce_platform.services.risk_service import RiskAssessor

        self._risk_assessor = RiskAssessor()
        self._approval_service = approval_service
        self._hitl_enabled = bool(settings.hitl_enabled)
        self._checkpointer = InMemorySaver()
        if self._hitl_enabled and self._approval_service is None:
            from agentic_commerce_platform.infrastructure.approvals.in_memory import (
                InMemoryApprovalStore,
            )
            from agentic_commerce_platform.services.approval_service import (
                ApprovalService,
            )

            self._approval_service = ApprovalService(
                InMemoryApprovalStore(
                    ttl_seconds=settings.approval_ttl_seconds,
                    reviewer_ids={settings.approval_reviewer_id},
                ),
                reviewer_ids={settings.approval_reviewer_id},
            )
            self._logger.warning(
                "approval_service_not_injected_using_in_memory_demo_store",
                extra={"error_code": "approval_store_fallback"},
            )
        self._nodes = WorkflowNodes(
            profile_agent=profile_agent,
            catalog_agent=catalog_agent,
            recommendation_agent=recommendation_agent,
            inventory_agent=inventory_agent,
            marketing_agent=marketing_agent,
            approval_service=self._approval_service,
            risk_assessor=self._risk_assessor,
        )
        if self._hitl_enabled:
            self._graph = build_hitl_recommendation_graph(
                self._nodes,
                checkpointer=self._checkpointer,
            )
        else:
            self._graph = build_recommendation_graph(self._nodes)
        self._responses: dict[str, WorkflowRecommendationResponse] = {}

    @property
    def agents(self) -> dict[str, object]:
        """Return the five explicitly injected agents for verification."""
        return {
            self._profile_agent.name: self._profile_agent,
            self._catalog_agent.name: self._catalog_agent,
            self._recommendation_agent.name: self._recommendation_agent,
            self._inventory_agent.name: self._inventory_agent,
            self._marketing_agent.name: self._marketing_agent,
        }

    @property
    def repositories(self) -> WorkflowRepositories:
        """Return the injected repository bundle (read-only visibility)."""
        return self._repositories

    @property
    def llm_provider(self) -> LLMProvider:
        """Return the injected LLM provider."""
        return self._llm_provider

    @property
    def settings(self) -> Settings:
        """Return the injected settings object."""
        return self._settings

    @property
    def graph(self) -> object:
        """Return the compiled LangGraph graph for structure inspection."""
        return self._graph

    async def run_workflow(
        self,
        request: RecommendationRequest,
        *,
        request_id: str | None = None,
    ) -> RecommendationWorkflowState:
        """Execute the LangGraph workflow and return its final typed state.

        Technical failures escape only as a failed workflow state; their full
        stack remains in server logs and is never returned through the API.
        """
        effective_request_id = (
            request_id.strip() if request_id and request_id.strip() else uuid4().hex
        )
        initial_state = build_initial_workflow_state(request, effective_request_id)
        initial_state["data_source"] = self._settings_data_source()
        started_at = time.perf_counter()

        with request_log_context(effective_request_id):
            self._logger.info(
                "workflow_started",
                extra={
                    "workflow_status": WorkflowStatus.RUNNING.value,
                    "scene": request.scene.value,
                    "num_items": request.num_items,
                },
            )
            last_state: RecommendationWorkflowState = initial_state
            try:
                # Stream full state snapshots instead of only awaiting a final
                # dict. If a graph-level exception occurs, the most recent
                # successful snapshot still contains prior nodes' agent results,
                # errors, warnings, and any products produced before the crash.
                graph_config = (
                    {"configurable": {"thread_id": effective_request_id}}
                    if self._hitl_enabled
                    else None
                )
                async with asyncio.timeout(self._settings.workflow_timeout_seconds):
                    stream = (
                        self._graph.astream(
                            initial_state,
                            config=graph_config,
                            stream_mode="values",
                        )
                        if graph_config is not None
                        else self._graph.astream(
                            initial_state,
                            stream_mode="values",
                        )
                    )
                    async for snapshot in stream:
                        if not isinstance(snapshot, dict):
                            raise TypeError(
                                "LangGraph workflow yielded a non-dict state snapshot"
                            )
                        last_state = cast(RecommendationWorkflowState, snapshot)
                if "__interrupt__" in last_state:
                    workflow_trace_id = self._record_workflow_event(
                        effective_request_id,
                        "workflow_paused",
                        status="pending",
                        data={"approval_id": last_state.get("approval_id")},
                    )
                    final_state = self._pending_state(
                        effective_request_id,
                        started_at,
                        previous_state=last_state,
                        workflow_trace_id=workflow_trace_id,
                    )
                else:
                    final_state = last_state
            except asyncio.TimeoutError:
                self._logger.error(
                    "workflow_timeout",
                    extra={"workflow_status": WorkflowStatus.FAILED.value},
                )
                final_state = self._failed_state(
                    request,
                    effective_request_id,
                    started_at,
                    previous_state=last_state,
                    data_source=self._settings_data_source(),
                    failure_code="workflow_timeout",
                )
            except Exception:
                self._logger.exception(
                    "workflow_execution_failed",
                    extra={"workflow_status": WorkflowStatus.FAILED.value},
                )
                final_state = self._failed_state(
                    request,
                    effective_request_id,
                    started_at,
                    previous_state=last_state,
                    data_source=self._settings_data_source(),
                )
            final_status = _status_value(final_state.get("workflow_status"))
            final_count = len(final_state.get("available_products", []))
            self._logger.info(
                "workflow_completed",
                extra={
                    "workflow_status": final_status,
                    "final_product_count": final_count,
                    "duration_ms": round(
                        (time.perf_counter() - started_at) * 1000.0, 2
                    ),
                },
            )
            return cast(RecommendationWorkflowState, final_state)

    async def run(
        self,
        request: RecommendationRequest,
        *,
        request_id: str | None = None,
    ) -> WorkflowRecommendationResponse:
        """Execute the workflow and return the aggregated public response."""
        state = await self.run_workflow(request, request_id=request_id)
        response = self._to_response(state)
        self._responses[response.request_id] = response
        return response

    async def resume_workflow(self, workflow_id: str) -> WorkflowRecommendationResponse:
        """Resume a paused graph after the server-side approval decision.

        The resume command contains only the approval ID. The approval state in
        the store is authoritative; clients cannot inject an approval decision
        through the command payload.
        """
        if self._approval_service is None:
            raise ValueError("HITL approval service is not configured")
        approval = self._approval_service.get_by_workflow(workflow_id)
        if approval is None:
            from agentic_commerce_platform.domain.errors import ApprovalNotFoundError

            raise ApprovalNotFoundError()
        if approval.status is ApprovalStatus.PENDING:
            from agentic_commerce_platform.domain.errors import ApprovalConflictError

            raise ApprovalConflictError(
                "Approval is still pending.",
                details={"status": approval.status.value},
            )
        config = {"configurable": {"thread_id": workflow_id}}
        started_at = time.perf_counter()
        last_state: RecommendationWorkflowState = {}
        try:
            async with asyncio.timeout(self._settings.workflow_timeout_seconds):
                async for snapshot in self._graph.astream(
                    Command(resume={"approval_id": approval.approval_id}),
                    config=config,
                    stream_mode="values",
                ):
                    if not isinstance(snapshot, dict):
                        raise TypeError("LangGraph resume yielded a non-dict state")
                    last_state = cast(RecommendationWorkflowState, snapshot)
        except Exception:
            self._logger.exception(
                "workflow_resume_failed",
                extra={"workflow_id": workflow_id},
            )
            raise
        if "__interrupt__" in last_state:
            if self._approval_service is None:
                raise RuntimeError("approval service missing during resume")
            # A re-interrupt should be exposed as pending, never as success.
            last_state = self._pending_state(
                workflow_id,
                started_at,
                previous_state=last_state,
            )
        else:
            last_state["workflow_trace_id"] = self._record_workflow_event(
                workflow_id,
                "workflow_resumed",
                status="success",
                data={"approval_id": approval.approval_id},
            )
        response = self._to_response(last_state)
        self._responses[workflow_id] = response
        return response

    def get_response(self, workflow_id: str) -> WorkflowRecommendationResponse | None:
        """Return the last response for a workflow in this process."""
        response = self._responses.get(workflow_id)
        if (
            response is not None
            and response.approval_status is ApprovalStatus.PENDING
            and response.approval_id
            and self._approval_service is not None
        ):
            approval = self._approval_service.get(response.approval_id)
            if approval.status is ApprovalStatus.EXPIRED:
                return response.model_copy(
                    update={
                        "approval_status": ApprovalStatus.EXPIRED,
                        "workflow_status": WorkflowStatus.FAILED,
                        "status": RecommendationStatus.FAILED,
                        "warnings": [
                            *response.warnings,
                            "approval_expired",
                        ],
                    }
                )
        return response

    @property
    def approval_service(self) -> ApprovalService | None:
        """Expose the injected approval service for API composition."""
        return self._approval_service

    def _pending_state(
        self,
        request_id: str,
        started_at: float,
        *,
        previous_state: RecommendationWorkflowState,
        workflow_trace_id: str | None = None,
    ) -> RecommendationWorkflowState:
        """Create a response state from a real LangGraph interrupt snapshot."""
        approval = (
            self._approval_service.get_by_workflow(request_id)
            if self._approval_service is not None
            else None
        )
        preserved = dict(previous_state)
        preserved.pop("__interrupt__", None)
        warnings = merge_unique_strings(
            preserved.get("warnings", []),
            ["approval_pending_human_review"],
        )
        risk = preserved.get("risk_assessment")
        if risk is None and approval is not None:
            risk = RiskAssessment(
                level=approval.risk_level,
                risk_codes=[RiskCode.APPROVAL_REQUIRED],
                warnings=["approval_required"],
                data_source=self._settings_data_source(),
                requires_approval=True,
                approval_id=approval.approval_id,
            )
        preserved.update(
            {
                "workflow_status": WorkflowStatus.PENDING_APPROVAL,
                "approval_required": True,
                "approval_id": approval.approval_id if approval else None,
                "approval_status": ApprovalStatus.PENDING,
                "risk_assessment": risk,
                "workflow_trace_id": workflow_trace_id,
                "warnings": warnings,
                "completed_at": None,
                "total_latency_ms": max(
                    0.0, (time.perf_counter() - started_at) * 1000.0
                ),
            }
        )
        return RecommendationWorkflowState(**preserved)

    def _to_response(
        self,
        state: RecommendationWorkflowState,
    ) -> WorkflowRecommendationResponse:
        """Aggregate a final state into the stable workflow response contract."""
        workflow_status = _workflow_status(state.get("workflow_status"))
        products = state.get("available_products", [])
        final_ids = {product.product_id for product in products}
        copies = [
            copy
            for copy in state.get("marketing_copies", [])
            if copy.product_id in final_ids
        ]
        status = {
            WorkflowStatus.SUCCESS: RecommendationStatus.SUCCESS,
            WorkflowStatus.PARTIAL_SUCCESS: RecommendationStatus.PARTIAL_SUCCESS,
            WorkflowStatus.PENDING_APPROVAL: RecommendationStatus.PENDING_APPROVAL,
            WorkflowStatus.REJECTED: RecommendationStatus.REJECTED,
            WorkflowStatus.FAILED: RecommendationStatus.FAILED,
            WorkflowStatus.RUNNING: RecommendationStatus.FAILED,
        }[workflow_status]
        provider_label = (
            "MockLLMProvider"
            if self._settings.llm_provider == "mock"
            else "配置的 LLM Provider"
        )
        messages = [
            f"结果使用配置的数据适配器与 {provider_label}；不是真实线上推荐。"
        ]
        degraded = any(
            result.degraded
            for result in state.get("agent_results", {}).values()
        ) or workflow_status is not WorkflowStatus.SUCCESS
        sources = sorted(
            {
                source
                for source in state.get("retrieval_sources", {}).values()
                if source
            }
        )
        data_source = (
            DataSource.DATABASE
            if self._settings.use_real_adapters
            else DataSource.IN_MEMORY_DEMO
        )
        approval_id = state.get("approval_id")
        approval = (
            self._approval_service.get(approval_id)
            if self._approval_service is not None and approval_id
            else None
        )
        risk = state.get("risk_assessment")
        if risk is None and self._settings.risk_assessment_enabled:
            risk = self._risk_assessor.assess(state)
        approval_status = state.get(
            "approval_status",
            ApprovalStatus.NOT_REQUIRED,
        )
        if not isinstance(approval_status, ApprovalStatus):
            approval_status = ApprovalStatus(str(approval_status))
        trace_ids = [
            result.trace_id
            for result in state.get("agent_results", {}).values()
            if result.trace_id
        ]
        if approval is not None and approval.trace_id:
            trace_ids.append(approval.trace_id)
        if state.get("workflow_trace_id"):
            trace_ids.append(state["workflow_trace_id"])
        if approval_status is ApprovalStatus.PENDING:
            messages.append("该工作流正在等待人工审批，尚未发布营销文案。")
        elif approval_status is ApprovalStatus.REJECTED:
            messages.append("人工审批已拒绝；推荐中间结果保留，但未继续发布。")
        return WorkflowRecommendationResponse(
            request_id=state["request_id"],
            user_id=state["user_id"],
            status=status,
            workflow_status=workflow_status,
            products=products,
            explanations={
                product_id: explanation
                for product_id, explanation in state.get("explanations", {}).items()
                if product_id in final_ids
            },
            marketing_copies=copies,
            unavailable_products=state.get("unavailable_products", []),
            inventory_alerts=state.get("inventory_alerts", []),
            risk_assessment=risk,
            approval_required=bool(state.get("approval_required", False)),
            approval_id=approval_id,
            approval_status=approval_status,
            agent_results=state.get("agent_results", {}),
            errors=state.get("errors", []),
            warnings=state.get("warnings", []),
            total_latency_ms=state.get("total_latency_ms", 0.0),
            data_source=data_source,
            retrieval_source=",".join(sources) if sources else None,
            embedding_provider=self._settings.embedding_provider,
            memory_source=state.get("memory_source"),
            trace_ids=list(dict.fromkeys(trace_ids)),
            degraded=degraded,
            llm_provider=self._settings.llm_provider,
            messages=messages,
        )

    def _record_workflow_event(
        self,
        workflow_id: str,
        event_type: str,
        *,
        status: str,
        data: dict[str, object] | None = None,
    ) -> str | None:
        """Record workflow pause/resume without affecting the workflow."""
        if self._trace_recorder is None:
            return None
        try:
            trace = self._trace_recorder.start_agent(
                agent_name="workflow",
                request_id=workflow_id,
                user_id=None,
                input_summary={"event_type": event_type},
                used_mock_llm=self._settings.llm_provider == "mock",
                used_real_llm=self._settings.llm_provider != "mock",
                data_source=self._settings_data_source(),
            )
            self._trace_recorder.record_event(
                trace,
                event_type=event_type,
                status=status,
                message=event_type,
                data=data or {},
            )
            self._trace_recorder.finish_agent(
                trace,
                status="success" if status != "pending" else "paused",
                output_summary={"event_type": event_type},
                latency_ms=0,
            )
            return trace.trace_id if trace else None
        except Exception:
            self._logger.warning("workflow_trace_event_failed", exc_info=True)
            return None

    def _settings_data_source(self) -> str:
        """Return the configured adapter provenance marker."""
        return "database" if self._settings.use_real_adapters else "in_memory_demo"

    def _failed_state(
        self,
        request: RecommendationRequest,
        request_id: str,
        started_at: float,
        *,
        previous_state: RecommendationWorkflowState | None = None,
        data_source: str,
        failure_code: str = "workflow_execution_failed",
    ) -> RecommendationWorkflowState:
        """Preserve the last successful graph snapshot on a graph-level failure."""
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        preserved = dict(previous_state or {})
        products = list(preserved.get("available_products", []))
        workflow_status = (
            WorkflowStatus.PARTIAL_SUCCESS if products else WorkflowStatus.FAILED
        )
        preserved.update(
            {
                "request_id": request_id,
                "user_id": request.user_id,
                "scene": request.scene.value,
                "num_items": request.num_items,
                "context": request.context,
                "current_node": "workflow",
                "workflow_status": workflow_status,
                "failed_stage": "workflow",
                "started_at": preserved.get("started_at") or now,
                "completed_at": now,
                "total_latency_ms": (time.perf_counter() - started_at) * 1000.0,
                "final_product_count": len(products),
                "agent_results": preserved.get("agent_results", {}),
                "available_products": products,
                "unavailable_products": preserved.get("unavailable_products", []),
                "inventory_alerts": preserved.get("inventory_alerts", []),
                "marketing_copies": preserved.get("marketing_copies", []),
                "data_source": data_source,
                "retrieval_sources": preserved.get("retrieval_sources", {}),
                "retrieval_scores": preserved.get("retrieval_scores", {}),
                "profile_source": preserved.get("profile_source"),
                "memory_source": preserved.get("memory_source"),
                "errors": merge_unique_strings(
                    preserved.get("errors", []),
                    [failure_code],
                ),
                "warnings": merge_unique_strings(
                    preserved.get("warnings", []),
                    [failure_code],
                ),
            }
        )
        return RecommendationWorkflowState(**preserved)


def _workflow_status(value: WorkflowStatus | str | None) -> WorkflowStatus:
    """Normalize a state status into the workflow enum."""
    if isinstance(value, WorkflowStatus):
        return value
    if isinstance(value, str):
        try:
            return WorkflowStatus(value)
        except ValueError:
            return WorkflowStatus.FAILED
    return WorkflowStatus.FAILED


def _status_value(value: WorkflowStatus | str | None) -> str:
    """Render a status for logging."""
    return _workflow_status(value).value
