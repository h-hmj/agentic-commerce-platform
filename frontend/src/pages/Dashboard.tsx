import { useState } from "react";
import { api, ApiError, apiBaseLabel } from "../api/client";
import type {
  ApprovalRequest,
  HealthResponse,
  McpInfo,
  Product,
  RequestForm,
  TraceResponse,
  UserProfile,
  WorkflowResponse,
} from "../api/types";
import { providerLabel, statusLabel } from "../format";
import { ApprovalPanel } from "../components/ApprovalPanel";
import { CatalogFallbackPanel } from "../components/CatalogFallbackPanel";
import { ErrorAlert } from "../components/ErrorAlert";
import { ExplanationPanel } from "../components/ExplanationPanel";
import { HealthPanel } from "../components/HealthPanel";
import { McpPanel } from "../components/McpPanel";
import { ProductList } from "../components/ProductList";
import { RequestForm as RequestFormView } from "../components/RequestForm";
import { RiskPanel } from "../components/RiskPanel";
import { TracePanel } from "../components/TracePanel";
import { UserProfilePanel } from "../components/UserProfilePanel";
import { WorkflowStatus } from "../components/WorkflowStatus";

function parseOptionalPrice(value: string): number | null {
  const parsed = Number(value);
  return value.trim() && Number.isFinite(parsed) ? parsed : null;
}

const INITIAL_FORM: RequestForm = {
  user_id: "u-demo-001",
  query: "适合学习的 Python 书籍",
  category: "",
  min_price: "",
  max_price: "",
  num_items: 3,
  hitl_demo: false,
};

export function Dashboard() {
  const [form, setForm] = useState<RequestForm>(INITIAL_FORM);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [workflow, setWorkflow] = useState<WorkflowResponse | null>(null);
  const [fallbackProducts, setFallbackProducts] = useState<Product[]>([]);
  const [traces, setTraces] = useState<TraceResponse[]>([]);
  const [approval, setApproval] = useState<ApprovalRequest | null>(null);
  const [mcpInfo, setMcpInfo] = useState<McpInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const loadTraces = async (result: WorkflowResponse) => {
    const settled = await Promise.allSettled(
      result.trace_ids.map((traceId) => api.trace(traceId)),
    );
    setTraces(
      settled
        .filter((item): item is PromiseFulfilledResult<TraceResponse> => item.status === "fulfilled")
        .map((item) => item.value),
    );
  };

  const applyWorkflow = async (result: WorkflowResponse) => {
    setWorkflow(result);
    if (result.products.length > 0) setFallbackProducts([]);
    await loadTraces(result);
    if (result.approval_id) {
      try {
        setApproval(await api.approval(result.approval_id));
      } catch (nextError) {
        setError(nextError as ApiError);
      }
    } else {
      setApproval(null);
    }
  };

  const recommend = async () => {
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      const currentHealth = await api.health();
      setHealth(currentHealth);
      try {
        setProfile(await api.profile(form.user_id));
      } catch (profileError) {
        setProfile(null);
        setError(profileError as ApiError);
      }
      try {
        setMcpInfo(await api.mcpInfo());
      } catch {
        setMcpInfo(null);
      }
      const result = await api.recommend({
        user_id: form.user_id,
        scene: "home",
        num_items: Math.max(1, Math.min(10, form.num_items)),
        context: {
          keywords: form.query.trim() ? [form.query.trim()] : [],
          category: form.category.trim() || null,
          demo_high_risk: form.hitl_demo,
          min_price: parseOptionalPrice(form.min_price),
          max_price: parseOptionalPrice(form.max_price),
        },
      });
      await applyWorkflow(result);
      if (result.products.length === 0) {
        try {
          const catalog = await api.catalogSearch({
            query: "",
            category: form.category.trim() || null,
            min_price: parseOptionalPrice(form.min_price),
            max_price: parseOptionalPrice(form.max_price),
            limit: 4,
          });
          setFallbackProducts(catalog.products);
        } catch {
          setFallbackProducts([]);
        }
      }
    } catch (nextError) {
      setError(nextError as ApiError);
      setWorkflow(null);
      setFallbackProducts([]);
      setApproval(null);
      setTraces([]);
    } finally {
      setLoading(false);
    }
  };

  const clear = () => {
    setForm(INITIAL_FORM);
    setHealth(null);
    setProfile(null);
    setWorkflow(null);
    setFallbackProducts([]);
    setTraces([]);
    setApproval(null);
    setMcpInfo(null);
    setError(null);
  };

  const onApproval = (value: ApprovalRequest) => setApproval(value);
  const onWorkflow = (value: WorkflowResponse) => void applyWorkflow(value);
  const onError = (value: ApiError) => setError(value);

  return (
    <div className="dashboard">
      <header className="topbar">
        <div>
          <p className="eyebrow">多智能体电商演示控制台</p>
          <h1>Agentic Commerce Platform</h1>
          <p className="subtitle">FastAPI 后端 · React 前端 · 支持 Mock 离线模式</p>
        </div>
        <div className="topbar-status">
          <span className="pill">接口：{statusLabel(health?.status ?? "unknown")}</span>
          <span className="pill">大模型：{providerLabel(health?.llm_provider)}</span>
          <span className="pill">MCP：{health?.mcp_enabled ? "已开启" : "未开启"}</span>
          <span className="pill">人工审批：{health?.hitl_enabled ? "已开启" : "未开启"}</span>
        </div>
      </header>

      <div className="layout">
        <aside className="sidebar">
          <RequestFormView
            form={form}
            loading={loading}
            onChange={setForm}
            onSubmit={recommend}
            onClear={clear}
          />
          <div className="panel side-note">
            <h3>连接</h3>
            <code>{apiBaseLabel}</code>
            <p className="note">前端只通过 HTTP 调用后端；不直接访问智能体、数据仓库或数据库。</p>
          </div>
        </aside>

        <main className="content">
          <ErrorAlert error={error} />
          {loading && <div className="alert alert-warn">正在请求工作流，请稍候...</div>}
          <HealthPanel health={health} />
          <UserProfilePanel profile={profile} />
          <WorkflowStatus workflow={workflow} />
          {workflow && (
            <>
              <ProductList products={workflow.products} explanations={workflow.explanations} />
              <CatalogFallbackPanel products={fallbackProducts} />
              <ExplanationPanel explanations={workflow.explanations} />
              <RiskPanel risk={workflow.risk_assessment} />
              <ApprovalPanel
                approval={approval}
                workflow={workflow}
                disabled={loading}
                onApproval={onApproval}
                onWorkflow={onWorkflow}
                onError={onError}
              />
              <TracePanel traces={traces} />
            </>
          )}
          <McpPanel info={mcpInfo} traces={traces} />
          <footer className="footer-note">
            演示控制台，不是生产级电商后台；无真实支付、订单、物流、登录或权限控制。
          </footer>
        </main>
      </div>
    </div>
  );
}
