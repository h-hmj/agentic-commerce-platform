import type { ReactNode } from "react";

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "good" | "warn" | "bad" | "neutral";
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}
