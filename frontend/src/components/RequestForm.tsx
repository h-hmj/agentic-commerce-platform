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
        <span className="note">支持 Mock 离线</span>
      </div>
      <label>
        用户编号（user_id）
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
      <div className="example-row">
        <span>快速试试：</span>
        <button type="button" onClick={() => update("query", "适合学习的 Python 书籍")}>Python 书籍</button>
        <button type="button" onClick={() => update("query", "数据科学入门")}>数据科学</button>
        <button type="button" onClick={() => update("query", "适合学习的 Java 书籍")}>Java 书籍</button>
      </div>
      <label>
        商品类目（可选）
        <input
          value={form.category}
          onChange={(event) => update("category", event.target.value)}
          placeholder="例如：books、electronics"
        />
      </label>
      <div className="split-fields">
        <label>
          最低价格
          <input
            type="number"
            min="0"
            value={form.min_price}
            onChange={(event) => update("min_price", event.target.value)}
          />
        </label>
        <label>
          最高价格
          <input
            type="number"
            min="0"
            value={form.max_price}
            onChange={(event) => update("max_price", event.target.value)}
          />
        </label>
      </div>
      <p className="note">价格用于“无匹配时浏览目录”的兜底；推荐主流程暂不支持价格过滤。</p>
      <label>
        推荐数量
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
        人工审批演示：强制生成高风险营销文案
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
