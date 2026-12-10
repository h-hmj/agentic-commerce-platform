const SENSITIVE_KEYS = new Set([
  "api_key",
  "apikey",
  "authorization",
  "cookie",
  "password",
  "secret",
  "token",
  "access_token",
  "refresh_token",
]);

export function truncate(value: unknown, limit = 400): string {
  const text =
    typeof value === "string" ? value : (JSON.stringify(value) ?? String(value ?? ""));
  if (text.length <= limit) return text;
  return `${text.slice(0, Math.max(0, limit - 1))}…`;
}

export function redactSensitive(value: unknown, depth = 0): unknown {
  if (depth > 6) return "<truncated>";
  if (Array.isArray(value)) return value.slice(0, 50).map((item) => redactSensitive(item, depth + 1));
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([key, item]) => [
        key,
        SENSITIVE_KEYS.has(key.toLowerCase()) ? "<redacted>" : redactSensitive(item, depth + 1),
      ]),
    );
  }
  if (typeof value === "string") return truncate(value, 1000);
  return value;
}

export function money(value: string | number): string {
  return `¥${value}`;
}

export function providerLabel(provider: string | undefined): string {
  return (
    {
      mock: "Mock 模拟模型",
      openai_compatible: "OpenAI 兼容接口",
    }[provider ?? ""] ?? provider ?? "未连接"
  );
}

export function statusLabel(status: string | undefined): string {
  return (
    {
      success: "成功",
      partial_success: "部分成功",
      failed: "失败",
      pending_approval: "等待审批",
      pending: "待处理",
      approved: "已批准",
      rejected: "已拒绝",
      expired: "已过期",
      cancelled: "已取消",
      degraded: "已降级",
      healthy: "正常",
      unhealthy: "异常",
      unknown: "未知",
      not_required: "无需审批",
    }[status ?? ""] ?? status ?? "未知"
  );
}

export function agentLabel(agent: string | undefined): string {
  return (
    {
      supervisor: "总调度",
      catalog_agent: "商品检索",
      user_profile_agent: "用户画像",
      recommendation_agent: "推荐排序",
      inventory_agent: "库存检查",
      marketing_agent: "营销文案",
    }[agent ?? ""] ?? agent ?? "未知环节"
  );
}

export function sourceLabel(source: string | null | undefined): string {
  return (
    {
      in_memory_demo: "内存演示数据",
      sqlite: "SQLite 数据库",
      database: "数据库",
      redis: "Redis 缓存",
      tool: "工具调用",
      rule: "规则引擎",
      rule_based: "规则引擎",
      llm: "大模型",
      mock: "Mock 模拟",
      tool_registry: "工具注册表",
      none: "无",
    }[source ?? ""] ?? source ?? "-"
  );
}

export function transportLabel(transport: string | undefined): string {
  return (
    {
      stdio: "标准输入输出（stdio）",
      "streamable-http": "HTTP 流式传输（streamable-http）",
    }[transport ?? ""] ?? transport ?? "-"
  );
}

export function actionLabel(action: string | undefined): string {
  return (
    {
      publish_marketing_copy: "发布营销文案",
      marketing_release: "发布营销内容",
    }[action ?? ""] ?? action ?? "-"
  );
}

export function riskLabel(level: string | undefined): string {
  return (
    {
      low: "低风险",
      medium: "中风险",
      high: "高风险",
      critical: "严重风险",
    }[level ?? ""] ?? level ?? "未知风险"
  );
}

export function statusTone(status: string): "good" | "warn" | "bad" | "neutral" {
  if (["success", "healthy", "approved"].includes(status)) return "good";
  if (["partial_success", "pending_approval", "pending", "degraded"].includes(status)) {
    return "warn";
  }
  if (["failed", "rejected", "expired", "cancelled"].includes(status)) return "bad";
  return "neutral";
}
