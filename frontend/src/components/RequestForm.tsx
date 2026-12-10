import type { FormEvent } from "react";
import type { RequestForm as RequestFormData } from "../api/types";

interface Props {
  form: RequestFormData;
  loading: boolean;
  onChange: (form: RequestFormData) => void;
  onSubmit: () => void;
  onClear: () => void;
}

export function RequestForm({ form, loading, onChange, onSubmit, onClear }: Props) {
  const update = <K extends keyof RequestFormData>(key: K, value: RequestFormData[K]) =>
    onChange({ ...form, [key]: value });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!loading) onSubmit();
  };

  return (
    <form className="request-form" onSubmit={submit}>
      <div className="panel-heading">
        <h2>推荐请求</h2>
        <span className="note">Mock / offline</span>
      </div>
      <label>
        user_id
        <input
          value={form.user_id}
          onChange={(event) => update("user_id", event.target.value)}
          autoComplete="off"
        />
      </label>
      <label>
        购物需求
        <textarea
          rows={3}
          value={form.query}
          onChange={(event) => update("query", event.target.value)}
        />
      </label>
      <label>
        category（可选）
        <input
          value={form.category}
          onChange={(event) => update("category", event.target.value)}
          placeholder="books / electronics"
        />
      </label>
      <div className="split-fields">
        <label>
          min_price
          <input
            type="number"
            min="0"
            value={form.min_price}
            onChange={(event) => update("min_price", event.target.value)}
          />
        </label>
        <label>
          max_price
          <input
            type="number"
            min="0"
            value={form.max_price}
            onChange={(event) => update("max_price", event.target.value)}
          />
        </label>
      </div>
      <p className="note">价格输入当前仅展示；workflow API 契约不包含价格过滤字段。</p>
      <label>
        num_items
        <input
          type="number"
          min={1}
          max={10}
          value={form.num_items}
          onChange={(event) => update("num_items", Number(event.target.value))}
        />
      </label>
      <label className="checkbox-label">
        <input
          type="checkbox"
          checked={form.hitl_demo}
          onChange={(event) => update("hitl_demo", event.target.checked)}
        />
        HITL 演示：强制高风险营销文案
      </label>
      <div className="button-row">
        <button type="submit" className="primary" disabled={loading}>
          {loading ? "请求中..." : "开始推荐"}
        </button>
        <button type="button" onClick={onClear} disabled={loading}>
          清空结果
        </button>
      </div>
    </form>
  );
}
