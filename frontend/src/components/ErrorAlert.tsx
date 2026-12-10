import type { ApiError } from "../api/client";

export function ErrorAlert({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      <strong>请求失败</strong>
      <span>
        {error.status ? `接口状态码 ${error.status} · ` : ""}
        错误类型 {error.code}：{error.message}
      </span>
      <small>系统不会自动反复重试；请检查服务或修改输入后手动重试。</small>
    </div>
  );
}
