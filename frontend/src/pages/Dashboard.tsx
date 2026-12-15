import { useEffect, useState } from "react";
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
import { ComparisonPanel } from "../components/ComparisonPanel";
import { ConversationPanel } from "../components/ConversationPanel";
import { ErrorAlert } from "../components/ErrorAlert";
import { ExplanationPanel } from "../components/ExplanationPanel";
import { HealthPanel } from "../components/HealthPanel";
import { HistoryPanel, type HistoryEntry } from "../components/HistoryPanel";
import { MarketingPanel } from "../components/MarketingPanel";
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

const HISTORY_KEY = "acp.history.v1";

function loadHistory(): HistoryEntry[] {
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? (parsed as HistoryEntry[]).slice(0, 5) : [];
  } catch {
    return [];
  }
}

function persistHistory(entries: HistoryEntry[]): void {
  try {
    window.localStorage.setItem(HISTORY_KEY, JSON.stringify(entries.slice(0, 5)));
  } catch {
    // A disabled/full localStorage must not break recommendation.
  }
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
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [conversationResetToken, setConversationResetToken] = useState(0);
  const [traces, setTraces] = useState<TraceResponse[]>([]);
  const [approval, setApproval] = useState<ApprovalRequest | null>(null);
  const [mcpInfo, setMcpInfo] = useState<McpInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    setHistory(loadHistory());
  }, []);

  const saveHistory = (result: WorkflowResponse, sourceForm: RequestForm) => {
    const entry: HistoryEntry = {
      request_id: result.request_id,
      user_id: sourceForm.user_id,
      query: sourceForm.query,
      category: sourceForm.category,
      min_price: sourceForm.min_price,
      max_price: sourceForm.max_price,
      num_items: sourceForm.num_items,
      hitl_demo: sourceForm.hitl_demo,
      created_at: new Date().toISOString(),
      status: result.workflow_status,
      product_count: result.products.length,
    };
    setHistory((previous) => {
      const next = [entry, ...previous.filter((item) => item.request_id !== entry.request_id)].slice(0, 5);
      persistHistory(next);
      return next;
    });
  };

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

  const applyWorkflow = async (result: WorkflowResponse, sourceForm: RequestForm = form) => {
    setWorkflow(result);
    setCompareIds((previous) =>
      previous.filter((productId) =>
        result.products.some((product) => product.product_id === productId),
      ),
    );
    if (result.products.length > 0) setFallbackProducts([]);
    saveHistory(result, sourceForm);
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
    setCompareIds([]);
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

  const restore = async (entry: HistoryEntry) => {
    if (loading) return;
    const restoredForm: RequestForm = {
      user_id: entry.user_id,
      query: entry.query,
      category: entry.category,
      min_price: entry.min_price,
      max_price: entry.max_price,
      num_items: entry.num_items,
      hitl_demo: entry.hitl_demo,
    };
    setForm(restoredForm);
    setLoading(true);
    setError(null);
    setCompareIds([]);
    try {
      const [currentHealth, currentProfile, currentMcp] = await Promise.all([
        api.health(),
        api.profile(entry.user_id).catch(() => null),
        api.mcpInfo().catch(() => null),
      ]);
      setHealth(currentHealth);
      setProfile(currentProfile);
      setMcpInfo(currentMcp);
      await applyWorkflow(await api.workflow(entry.request_id), restoredForm);
    } catch (nextError) {
      setError(nextError as ApiError);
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
    setCompareIds([]);
    setConversationResetToken((value) => value + 1);
    setTraces([]);
    setApproval(null);
    setMcpInfo(null);
    setError(null);
  };

  const toggleCompare = (productId: string) => {
    setCompareIds((previous) => {
      if (previous.includes(productId)) {
        return previous.filter((id) => id !== productId);
      }
      return previous.length >= 3 ? previous : [...previous, productId];
    });
  };

  const clearHistory = () => {
    setHistory([]);
    persistHistory([]);
  };

  const onApproval = (value: ApprovalRequest) => setApproval(value);
  const onWorkflow = (value: WorkflowResponse) => void applyWorkflow(value);
  const onConversationWorkflow = (
    value: WorkflowResponse,
    query: string,
    context: { min_price?: number | null; max_price?: number | null },
  ) => {
    const nextForm: RequestForm = {
      ...form,
      query,
      min_price: context.min_price != null ? String(context.min_price) : "",
      max_price: context.max_price != null ? String(context.max_price) : "",
    };
    setForm(nextForm);
    void applyWorkflow(value, nextForm);
  };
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
          <HistoryPanel
            entries={history}
            loading={loading}
            onRestore={restore}
            onClear={clearHistory}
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
          <ConversationPanel
            form={form}
            loading={loading}
            resetToken={conversationResetToken}
            onWorkflow={onConversationWorkflow}
            onError={onError}
          />
          <HealthPanel health={health} />
          <UserProfilePanel profile={profile} />
          <WorkflowStatus workflow={workflow} />
          {workflow && (
            <>
              <ProductList
                products={workflow.products}
                explanations={workflow.explanations}
                selectedIds={compareIds}
                onToggleCompare={toggleCompare}
              />
              <ComparisonPanel
                products={workflow.products}
                explanations={workflow.explanations}
                selectedIds={compareIds}
                onClear={() => setCompareIds([])}
              />
              <CatalogFallbackPanel products={fallbackProducts} />
              <ExplanationPanel explanations={workflow.explanations} />
              <MarketingPanel
                copies={workflow.marketing_copies ?? []}
                products={workflow.products}
              />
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
