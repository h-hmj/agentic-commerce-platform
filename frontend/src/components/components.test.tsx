import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type {
  ApprovalRequest,
  MarketingCopy,
  McpInfo,
  Product,
  RiskAssessment,
  TraceResponse,
  WorkflowResponse,
} from "../api/types";
import { ApprovalPanel } from "./ApprovalPanel";
import { CatalogFallbackPanel } from "./CatalogFallbackPanel";
import { ComparisonPanel } from "./ComparisonPanel";
import { ConversationPanel } from "./ConversationPanel";
import { HistoryPanel } from "./HistoryPanel";
import { MarketingPanel } from "./MarketingPanel";
import { McpPanel } from "./McpPanel";
import { ProductList } from "./ProductList";
import { RequestForm } from "./RequestForm";
import { RiskPanel } from "./RiskPanel";
import { TracePanel } from "./TracePanel";

const product: Product = {
  product_id: "p-001",
  name: "Python 编程实战",
  category: "books",
  price: "89.00",
  stock: 2,
  tags: ["python"],
};

const workflow = {
  request_id: "wf-1",
  user_id: "u-demo-001",
  status: "pending_approval",
  workflow_status: "pending_approval",
  products: [product],
  explanations: {},
  marketing_copies: [],
  unavailable_products: [],
  inventory_alerts: [],
  risk_assessment: null,
  approval_required: true,
  approval_id: "apr-1",
  approval_status: "pending",
  agent_results: {},
  errors: [],
  warnings: [],
  total_latency_ms: 1,
  data_source: "in_memory_demo",
  trace_ids: [],
  degraded: true,
  llm_provider: "mock",
  messages: [],
} as WorkflowResponse;

const approval: ApprovalRequest = {
  approval_id: "apr-1",
  workflow_id: "wf-1",
  request_type: "marketing_release",
  target_id: "p-001",
  reason: "demo risk",
  risk_level: "high",
  proposed_action: "publish_marketing_copy",
  status: "pending",
  created_at: "2026-01-01T00:00:00Z",
  expires_at: "2026-01-01T00:30:00Z",
};

describe("frontend components", () => {
  it("renders products only from supplied data", () => {
    render(<ProductList products={[product]} explanations={{}} />);
    expect(screen.getByText("Python 编程实战")).toBeInTheDocument();
    expect(screen.getByText("低库存")).toBeInTheDocument();
    expect(screen.getByText(/p-001/)).toBeInTheDocument();
  });

  it("renders empty product state", () => {
    render(<ProductList products={[]} explanations={{}} />);
    expect(screen.getByText(/空商品列表/)).toBeInTheDocument();
  });

  it("renders marketing copy with compliance and style", () => {
    const copy: MarketingCopy = {
      product_id: "p-001",
      copy: "为你精选。Python 编程实战，售价 ¥89.00。",
      style: "premium",
      compliance_passed: true,
      warnings: [],
      provider: "mock",
    };
    render(<MarketingPanel copies={[copy]} products={[product]} />);
    expect(screen.getByText("营销文案")).toBeInTheDocument();
    expect(screen.getByText(/Python 编程实战，售价/)).toBeInTheDocument();
    expect(screen.getByText("品质精选")).toBeInTheDocument();
    expect(screen.getByText("合规检查通过")).toBeInTheDocument();
  });

  it("renders multi-turn conversation with follow-up examples", () => {
    render(
      <ConversationPanel
        form={{
          user_id: "u-demo-001",
          query: "Python 书籍",
          category: "",
          min_price: "40",
          max_price: "99",
          num_items: 3,
          hitl_demo: false,
        }}
        loading={false}
        resetToken={0}
        onWorkflow={vi.fn()}
        onError={vi.fn()}
      />,
    );
    expect(screen.getByText("多轮会话")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "再便宜一点" })).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/继续追问/)).toBeInTheDocument();
  });

  it("renders side-by-side comparison for two products", () => {
    const second: Product = {
      ...product,
      product_id: "p-008",
      name: "数据科学入门",
      price: "129.00",
    };
    const explanation = {
      product_id: "p-001",
      reasons: ["semantic retrieval score 0.4"],
      matched_profile_tags: ["python"],
      matched_product_tags: ["python"],
      price_reason: "价格在画像区间内",
      inventory_reason: "库存充足",
      retrieval_source: "vector",
      retrieval_score: 0.4,
      rule_version: "rec-rules-v1",
      explanation_source: "rule_based",
    };
    render(
      <ComparisonPanel
        products={[product, second]}
        explanations={{ "p-001": explanation }}
        selectedIds={["p-001", "p-008"]}
        onClear={vi.fn()}
      />,
    );
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("数据科学入门")).toBeInTheDocument();
    expect(screen.getByText("检索来源 / 分数")).toBeInTheDocument();
  });

  it("renders local recommendation history with restore action", () => {
    const onRestore = vi.fn();
    render(
      <HistoryPanel
        entries={[
          {
            request_id: "wf-1",
            user_id: "u-demo-001",
            query: "Python 书籍",
            category: "",
            min_price: "40",
            max_price: "99",
            num_items: 3,
            hitl_demo: false,
            created_at: "2026-01-01T00:00:00Z",
            status: "success",
            product_count: 1,
          },
        ]}
        loading={false}
        onRestore={onRestore}
        onClear={vi.fn()}
      />,
    );
    expect(screen.getByText("Python 书籍")).toBeInTheDocument();
    expect(screen.getByText(/成功/)).toBeInTheDocument();
  });

  it("labels catalog fallback as not a workflow recommendation", () => {
    render(<CatalogFallbackPanel products={[product]} />);
    expect(screen.getByText(/不是本次工作流的推荐结果/)).toBeInTheDocument();
    expect(screen.getByText("Python 编程实战")).toBeInTheDocument();
  });

  it("renders risk text and codes", () => {
    const risk: RiskAssessment = {
      level: "high",
      risk_codes: ["approval_required"],
      warnings: ["marketing_compliance_requires_approval"],
      data_source: "in_memory_demo",
      requires_approval: true,
      approval_id: "apr-1",
    };
    render(<RiskPanel risk={risk} />);
    expect(screen.getAllByText("高风险").length).toBeGreaterThan(0);
    expect(screen.getByText(/approval_required/)).toBeInTheDocument();
  });

  it("renders missing risk safely", () => {
    render(<RiskPanel risk={null} />);
    expect(screen.getByText(/没有返回 risk_assessment/)).toBeInTheDocument();
  });

  it("renders pending approval", () => {
    render(
      <ApprovalPanel
        approval={approval}
        workflow={workflow}
        disabled={false}
        onApproval={vi.fn()}
        onWorkflow={vi.fn()}
        onError={vi.fn()}
      />,
    );
    expect(screen.getByText("人工审批")).toBeInTheDocument();
    expect(screen.getByText(/等待人工审核/)).toBeInTheDocument();
    expect(screen.getByText("批准并恢复")).toBeInTheDocument();
  });

  it("renders MCP tools and boundary note", () => {
    const info: McpInfo = {
      enabled: true,
      transport: "stdio",
      user_id: "u-demo-001",
      note: "metadata only",
      tools: [
        {
          name: "get_user_profile",
          description: "profile",
          input_schema: { type: "object" },
          required_capabilities: ["profile:read"],
          data_scope: "current_user",
          read_only: true,
        },
      ],
    };
    const traces = [
      {
        agent_name: "catalog_agent",
        tool_calls: [{ tool_name: "get_user_profile", status: "success", latency_ms: 1 }],
      },
    ] as unknown as TraceResponse[];
    render(<McpPanel info={info} traces={traces} />);
    expect(screen.getByText(/get_user_profile/)).toBeInTheDocument();
    expect(screen.getByText("本轮调用 1 次")).toBeInTheDocument();
    expect(screen.getByText(/前端不直接执行 MCP/)).toBeInTheDocument();
  });

  it("redacts trace secrets and truncates summaries", () => {
    const trace = {
      trace_id: "t-1",
      agent_name: "catalog_agent",
      status: "success",
      latency_ms: 1,
      used_mock_llm: true,
      used_real_llm: false,
      data_source: "in_memory_demo",
      warnings: [],
      error_code: null,
      retry_count: 0,
      degraded: false,
      security_risk: "none",
      security_events: [],
      events: [],
      tool_calls: [
        {
          tool_name: "search_catalog",
          status: "success",
          latency_ms: 1,
          arguments_summary: { api_key: "secret", prompt: "x".repeat(2000) },
          output_summary: { token: "hidden" },
        },
      ],
    } as unknown as TraceResponse;
    render(<TracePanel traces={[trace]} />);
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
    expect(screen.queryByText("hidden")).not.toBeInTheDocument();
  });

  it("disables submit while loading", () => {
    const noop = vi.fn();
    render(
      <RequestForm
        form={{
          user_id: "u-demo-001",
          query: "python",
          category: "",
          min_price: "",
          max_price: "",
          num_items: 2,
          hitl_demo: false,
        }}
        loading
        onChange={noop}
        onSubmit={noop}
        onClear={noop}
      />,
    );
    expect(screen.getByRole("button", { name: "请求中..." })).toBeDisabled();
  });
});
