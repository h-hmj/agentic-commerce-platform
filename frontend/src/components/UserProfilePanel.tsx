import type { UserProfile } from "../api/types";
import { sourceLabel } from "../format";

export function UserProfilePanel({ profile }: { profile: UserProfile | null }) {
  if (!profile) return <section className="panel muted">尚未加载用户画像。</section>;
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>用户画像</h2>
        <span className="note">{profile.user_id}</span>
      </div>
      <div className="stat-grid">
        <div><span>用户标签</span><strong>{profile.segments.join("，") || "-"}</strong></div>
        <div><span>偏好类目</span><strong>{profile.preferred_categories.join("，") || "-"}</strong></div>
        <div><span>价格偏好</span><strong>{profile.price_range?.min_price ?? "-"} ~ {profile.price_range?.max_price ?? "-"}</strong></div>
        <div><span>画像来源</span><strong>{sourceLabel(profile.profile_source)}</strong></div>
        <div><span>记忆来源</span><strong>{sourceLabel(profile.memory_source)}</strong></div>
        <div><span>是否持久化</span><strong>{profile.profile_persisted ? "是" : "否"}</strong></div>
      </div>
      {profile.warnings?.length > 0 && (
        <div className="alert alert-warn">{profile.warnings.join(", ")}</div>
      )}
      <p className="note">只展示演示画像，不展示敏感隐私数据。</p>
    </section>
  );
}
