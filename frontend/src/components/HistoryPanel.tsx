import { statusLabel } from "../format";

export interface HistoryEntry {
  request_id: string;
  user_id: string;
  query: string;
  category: string;
  min_price: string;
  max_price: string;
  num_items: number;
  hitl_demo: boolean;
  created_at: string;
  status: string;
  product_count: number;
}

export function HistoryPanel({
  entries,
  loading,
  onRestore,
  onClear,
}: {
  entries: HistoryEntry[];
  loading: boolean;
  onRestore: (entry: HistoryEntry) => void;
  onClear: () => void;
}) {
  return (
    <section className="panel history-panel">
      <div className="panel-heading">
        <h3>最近推荐</h3>
        {entries.length > 0 && (
          <button type="button" onClick={onClear} disabled={loading}>清空历史</button>
        )}
      </div>
      {entries.length === 0 ? (
        <p className="note">完成一次推荐后，最近 5 条记录会保存在当前浏览器。</p>
      ) : (
        <div className="history-list">
          {entries.map((entry) => (
            <div className="history-item" key={entry.request_id}>
              <div>
                <strong>{entry.query || "（空查询）"}</strong>
                <small>
                  {entry.user_id} · {entry.product_count} 件 · {statusLabel(entry.status)}
                </small>
              </div>
              <button
                type="button"
                onClick={() => onRestore(entry)}
                disabled={loading}
              >
                恢复
              </button>
            </div>
          ))}
        </div>
      )}
      <p className="note">
        历史只保存查询摘要和 workflow 编号，不保存 API Key；恢复时会重新读取后端记录。
      </p>
    </section>
  );
}
