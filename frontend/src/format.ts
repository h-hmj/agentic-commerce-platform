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
