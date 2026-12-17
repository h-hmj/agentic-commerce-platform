import { useEffect, useState } from "react";
import { api, type ApiError } from "../api/client";
import type { RequestForm, WorkflowResponse } from "../api/types";

type ChatMessage = { role: "user" | "assistant"; content: string; meta?: string };

const INTENT_LABELS: Record<string, string> = {
  query: "新需求",
  cheaper: "再便宜一点",
  max_price: "设置最高价",
  min_price: "设置最低价",
  clear_price: "清空价格",
  in_stock: "只看有货",
  rerun: "重新推荐",
};

export function ConversationPanel({
  form,
  loading,
  resetToken,
  onWorkflow,
  onError,
}: {
  form: RequestForm;
  loading: boolean;
  resetToken: number;
  onWorkflow: (
    workflow: WorkflowResponse,
    query: string,
    context: { min_price?: number | null; max_price?: number | null },
  ) => void;
  onError: (error: ApiError) => void;
}) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [currentQuery, setCurrentQuery] = useState("");
  const [currentPrice, setCurrentPrice] = useState<string>("未设置");

  useEffect(() => {
    setConversationId(null);
    setMessages([]);
    setInput("");
    setCurrentQuery("");
    setCurrentPrice("未设置");
  }, [resetToken]);

  const busy = sending || loading;

  const send = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || busy) return;
    setSending(true);
    setInput("");
    setMessages((previous) => [...previous, { role: "user", content: text }]);
    try {
      let id = conversationId;
      if (!id) {
        const created = await api.createConversation({
          user_id: form.user_id,
          query: form.query,
          category: form.category.trim() || null,
          min_price: form.min_price.trim() ? Number(form.min_price) : null,
          max_price: form.max_price.trim() ? Number(form.max_price) : null,
          num_items: form.num_items,
          hitl_demo: form.hitl_demo,
        });
        id = created.conversation_id;
        setConversationId(id);
      }
      const turn = await api.sendConversationMessage(id, text);
      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: turn.assistant_message,
          meta: `意图：${INTENT_LABELS[turn.intent] ?? turn.intent} · 来源：${
            turn.intent_source === "llm" ? "LLM 解析" : "规则兜底"
          }`,
        },
      ]);
      setCurrentQuery(turn.query);
      setCurrentPrice(
        turn.context.max_price != null ? `≤ ¥${turn.context.max_price}` : "未设置",
      );
      onWorkflow(turn.workflow, turn.query, turn.context);
    } catch (error) {
      onError(error as ApiError);
    } finally {
      setSending(false);
    }
  };

  const newConversation = () => {
    if (busy) return;
    setConversationId(null);
    setMessages([]);
    setCurrentQuery("");
    setCurrentPrice("未设置");
    setInput("");
  };

  return (
    <section className="panel conversation-panel">
      <div className="panel-heading">
        <div>
          <h2>多轮会话</h2>
          <p className="note">支持“再便宜一点”“预算 100”“只看有货的”等追问</p>
        </div>
        <button type="button" onClick={newConversation} disabled={busy}>
          新会话
        </button>
      </div>
      {conversationId && (
        <p className="note">
          会话：{conversationId} · 当前需求：{currentQuery || "未开始"} · 最高价：{currentPrice}
        </p>
      )}
      <div className="chat-window">
        {messages.length === 0 ? (
          <p className="muted">
            先输入一个需求，例如“适合学习的 Python 书籍”。之后的追问会复用同一会话。
          </p>
        ) : (
          messages.map((message, index) => (
            <div className={`chat-message chat-${message.role}`} key={`${message.role}-${index}`}>
              <strong>{message.role === "user" ? "你" : "推荐助手"}</strong>
              <span>{message.content}</span>
              {message.meta && <small className="chat-meta">{message.meta}</small>}
            </div>
          ))
        )}
        {sending && <p className="note">正在执行工作流...</p>}
      </div>
      <div className="example-row">
        <span>追问：</span>
        <button type="button" disabled={busy} onClick={() => void send("再便宜一点")}>再便宜一点</button>
        <button type="button" disabled={busy} onClick={() => void send("只看有货的")}>只看有货</button>
        <button type="button" disabled={busy} onClick={() => void send("预算 100")}>预算 100</button>
      </div>
      <form
        className="chat-form"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="继续追问，例如：再便宜一点"
          disabled={busy}
        />
        <button className="primary" type="submit" disabled={busy || !input.trim()}>
          {sending ? "发送中..." : "发送"}
        </button>
      </form>
      <p className="note">
        会话状态保存在后端进程内存中，重启后端会丢失；前端只保存当前页面会话。
        会话参数在创建时固定，修改左侧表单后请点“新会话”。
      </p>
    </section>
  );
}
