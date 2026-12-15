import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./client";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetch(handler: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  const spy = vi.fn(handler);
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API client", () => {
  it("parses health", async () => {
    mockFetch(async () => jsonResponse({ status: "healthy", llm_provider: "mock" }));
    await expect(api.health()).resolves.toMatchObject({ status: "healthy" });
  });

  it("sends recommendation payload", async () => {
    const spy = mockFetch(async () => jsonResponse({ request_id: "wf-1", products: [] }));
    await api.recommend({
      user_id: "u-demo-001",
      scene: "home",
      num_items: 2,
      context: {
        keywords: ["python"],
        demo_high_risk: true,
        min_price: 40,
        max_price: 100,
      },
    });
    expect(spy).toHaveBeenCalledWith(
      "/api/v1/workflow/recommend",
      expect.objectContaining({ method: "POST" }),
    );
    expect(String(spy.mock.calls[0][1]?.body)).toContain("demo_high_risk");
    expect(String(spy.mock.calls[0][1]?.body)).toContain('"min_price":40');
  });

  it.each([
    [422, "validation_error"],
    [403, "approval_forbidden"],
    [404, "approval_not_found"],
    [409, "approval_conflict"],
    [500, "internal_error"],
  ])("preserves HTTP %s error code", async (status, code) => {
    mockFetch(async () =>
      jsonResponse({ error: { code, message: "safe message", details: { x: 1 } } }, status),
    );
    await expect(api.health()).rejects.toMatchObject({ status, code });
  });

  it("maps connection failure", async () => {
    mockFetch(async () => {
      throw new TypeError("fetch failed");
    });
    await expect(api.health()).rejects.toMatchObject({ code: "network_error" });
  });

  it("maps timeout", async () => {
    mockFetch(async () => {
      throw new DOMException("aborted", "AbortError");
    });
    await expect(api.health()).rejects.toMatchObject({ code: "timeout" });
  });

  it("rejects non-JSON response", async () => {
    mockFetch(async () => new Response("not-json", { status: 200 }));
    await expect(api.health()).rejects.toBeInstanceOf(ApiError);
  });

  it("calls approve, reject, and resume", async () => {
    const spy = mockFetch(async (input) => {
      if (String(input).endsWith("/resume")) {
        return jsonResponse({ request_id: "wf-1", workflow_status: "success" });
      }
      return jsonResponse({ approval_id: "apr-1", status: "approved" });
    });
    await api.approve("apr-1", "demo-reviewer", "ok");
    await api.reject("apr-1", "demo-reviewer", "no");
    await api.resume("wf-1");
    expect(spy.mock.calls.map((call) => String(call[0]))).toEqual([
      "/api/v1/approvals/apr-1/approve",
      "/api/v1/approvals/apr-1/reject",
      "/api/v1/workflows/wf-1/resume",
    ]);
  });

  it("searches the real catalog for empty-result fallback", async () => {
    const spy = mockFetch(async () => jsonResponse({ products: [], matched_count: 0 }));
    await api.catalogSearch({
      query: "",
      category: "books",
      min_price: 20,
      max_price: 100,
      limit: 4,
    });
    expect(spy).toHaveBeenCalledWith(
      "/api/v1/catalog/search",
      expect.objectContaining({ method: "POST" }),
    );
    expect(String(spy.mock.calls[0][1]?.body)).toContain('"category":"books"');
  });

  it("creates conversations and sends follow-up messages", async () => {
    const spy = mockFetch(async (input) => {
      if (String(input).endsWith("/conversations")) {
        return jsonResponse({ conversation_id: "conv-1" });
      }
      return jsonResponse({ conversation_id: "conv-1", assistant_message: "ok" });
    });
    await api.createConversation({ user_id: "u-demo-001", num_items: 3 });
    await api.sendConversationMessage("conv-1", "再便宜一点");
    expect(spy.mock.calls[0][0]).toBe("/api/v1/conversations");
    expect(spy.mock.calls[1][0]).toBe("/api/v1/conversations/conv-1/messages");
  });

  it("requests trace, approval, workflow and MCP info", async () => {
    const paths: string[] = [];
    mockFetch(async (input) => {
      paths.push(String(input));
      return jsonResponse({ ok: true });
    });
    await api.trace("trace-1");
    await api.approval("apr-1");
    await api.workflow("wf-1");
    await api.mcpInfo();
    expect(paths).toEqual([
      "/api/v1/traces/trace-1",
      "/api/v1/approvals/apr-1",
      "/api/v1/workflows/wf-1",
      "/api/v1/mcp/info",
    ]);
  });
});
