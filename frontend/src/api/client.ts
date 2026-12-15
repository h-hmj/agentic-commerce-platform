import type {
  ApprovalRequest,
  CatalogSearchResponse,
  ConversationInfo,
  ConversationTurnResponse,
  HealthResponse,
  McpInfo,
  TraceResponse,
  UserProfile,
  WorkflowResponse,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const TIMEOUT_MS = Number(import.meta.env.VITE_API_TIMEOUT_MS ?? "30000");

export const apiBaseLabel = API_BASE || "same-origin / Vite proxy";

export class ApiError extends Error {
  readonly code: string;
  readonly status?: number;
  readonly details?: unknown;

  constructor(
    message: string,
    code = "api_error",
    status?: number,
    details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body) headers.set("Content-Type", "application/json");

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });
    const text = await response.text();
    let body: unknown = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        throw new ApiError("后端返回了非 JSON 响应。", "invalid_json", response.status);
      }
    }
    if (!response.ok) {
      const envelope =
        body && typeof body === "object" && "error" in body
          ? (body as { error?: { code?: string; message?: string; details?: unknown } })
              .error
          : undefined;
      const detail =
        body && typeof body === "object" && "detail" in body
          ? String((body as { detail?: unknown }).detail ?? "")
          : "";
      throw new ApiError(
        envelope?.message || detail || `请求失败（HTTP ${response.status}）。`,
        envelope?.code || `http_${response.status}`,
        response.status,
        envelope?.details,
      );
    }
    if (!body || typeof body !== "object") {
      throw new ApiError("后端响应格式异常。", "invalid_response", response.status);
    }
    return body as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("请求后端超时，请稍后重试。", "timeout");
    }
    throw new ApiError(
      "无法连接后端 API，请确认服务已启动且 Base URL 正确。",
      "network_error",
    );
  } finally {
    window.clearTimeout(timer);
  }
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  recommend: (payload: {
    user_id: string;
    scene: string;
    num_items: number;
    context: {
      keywords: string[];
      category?: string | null;
      demo_high_risk?: boolean;
      min_price?: number | null;
      max_price?: number | null;
    };
  }) =>
    request<WorkflowResponse>("/api/v1/workflow/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  profile: (userId: string) =>
    request<UserProfile>(`/api/v1/users/${encodeURIComponent(userId)}/profile`),
  catalogSearch: (payload: {
    query?: string;
    category?: string | null;
    min_price?: number | null;
    max_price?: number | null;
    limit?: number;
  }) =>
    request<CatalogSearchResponse>("/api/v1/catalog/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  trace: (traceId: string) =>
    request<TraceResponse>(`/api/v1/traces/${encodeURIComponent(traceId)}`),
  approval: (approvalId: string) =>
    request<ApprovalRequest>(`/api/v1/approvals/${encodeURIComponent(approvalId)}`),
  approve: (approvalId: string, operatorId = "demo-reviewer", reason = "") =>
    request<ApprovalRequest>(`/api/v1/approvals/${encodeURIComponent(approvalId)}/approve`, {
      method: "POST",
      body: JSON.stringify({ operator_id: operatorId, reason }),
    }),
  reject: (approvalId: string, operatorId = "demo-reviewer", reason = "") =>
    request<ApprovalRequest>(`/api/v1/approvals/${encodeURIComponent(approvalId)}/reject`, {
      method: "POST",
      body: JSON.stringify({ operator_id: operatorId, reason }),
    }),
  workflow: (workflowId: string) =>
    request<WorkflowResponse>(`/api/v1/workflows/${encodeURIComponent(workflowId)}`),
  resume: (workflowId: string) =>
    request<WorkflowResponse>(
      `/api/v1/workflows/${encodeURIComponent(workflowId)}/resume`,
      { method: "POST" },
    ),
  mcpInfo: () => request<McpInfo>("/api/v1/mcp/info"),
  createConversation: (payload: {
    user_id: string;
    query?: string;
    category?: string | null;
    min_price?: number | null;
    max_price?: number | null;
    num_items?: number;
    hitl_demo?: boolean;
  }) =>
    request<{ conversation_id: string }>("/api/v1/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendConversationMessage: (conversationId: string, message: string) =>
    request<ConversationTurnResponse>(
      `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
      { method: "POST", body: JSON.stringify({ message }) },
    ),
  getConversation: (conversationId: string) =>
    request<ConversationInfo>(
      `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    ),
};
