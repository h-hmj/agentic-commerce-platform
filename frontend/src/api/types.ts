export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  llm_provider: string;
  llm_configured: boolean;
  redis_configured: boolean;
  database_configured: boolean;
  vector_store_type: "local" | "qdrant";
  trace_store_status: string;
  security_enabled: boolean;
  evaluation_enabled: boolean;
  mcp_enabled: boolean;
  mcp_transport: string;
  hitl_enabled: boolean;
  explanation_enabled: boolean;
  risk_assessment_enabled: boolean;
}

export interface RequestForm {
  user_id: string;
  query: string;
  category: string;
  min_price: string;
  max_price: string;
  num_items: number;
  hitl_demo: boolean;
}

export interface Product {
  product_id: string;
  name: string;
  category: string;
  description?: string | null;
  brand?: string | null;
  price: string;
  stock: number;
  tags: string[];
}

export interface ProductExplanation {
  product_id: string;
  reasons: string[];
  matched_profile_tags: string[];
  matched_product_tags: string[];
  price_reason: string;
  inventory_reason: string;
  retrieval_source?: string | null;
  retrieval_score?: number | null;
  rule_version: string;
  explanation_source: string;
}

export interface RiskAssessment {
  level: "low" | "medium" | "high" | "critical" | string;
  risk_codes: string[];
  warnings: string[];
  data_source: string;
  requires_approval: boolean;
  approval_id?: string | null;
}

export interface MarketingCopy {
  product_id: string;
  copy: string;
  style: string;
  compliance_passed: boolean;
  warnings: string[];
  provider: string;
}

export interface WorkflowResponse {
  request_id: string;
  user_id: string;
  status: string;
  workflow_status: string;
  products: Product[];
  explanations: Record<string, ProductExplanation>;
  marketing_copies: MarketingCopy[];
  unavailable_products: Product[];
  inventory_alerts: Array<Record<string, unknown>>;
  risk_assessment?: RiskAssessment | null;
  approval_required: boolean;
  approval_id?: string | null;
  approval_status: string;
  agent_results: Record<string, AgentResult>;
  errors: string[];
  warnings: string[];
  total_latency_ms: number;
  data_source: string;
  retrieval_source?: string | null;
  memory_source?: string | null;
  trace_ids: string[];
  degraded: boolean;
  llm_provider: string;
  messages: string[];
}

export interface AgentResult {
  agent_name: string;
  success: boolean;
  data?: Record<string, unknown>;
  confidence?: number | null;
  error?: string | null;
  latency_ms?: number;
  trace_id?: string | null;
  degraded?: boolean;
}

export interface UserProfile {
  user_id: string;
  segments: string[];
  preferred_categories: string[];
  price_range?: { min_price?: string | null; max_price?: string | null };
  recent_interests: string[];
  profile_source: string;
  memory_source?: string | null;
  data_source: string;
  profile_persisted?: boolean;
  degraded?: boolean;
  warnings: string[];
}

export interface ToolCallTrace {
  tool_name: string;
  status: string;
  success?: boolean;
  latency_ms: number;
  attempts?: number;
  retry_count?: number;
  error_code?: string | null;
  arguments_summary?: unknown;
  output_summary?: unknown;
}

export interface SecurityEvent {
  event_type: string;
  risk_level: string;
  categories: string[];
  message?: string;
  source?: string;
}

export interface TraceEvent {
  event_type: string;
  status: string;
  message?: string;
  occurred_at?: string;
}

export interface TraceResponse {
  trace_id: string;
  workflow_id?: string | null;
  user_id?: string | null;
  agent_name: string;
  status: string;
  latency_ms: number;
  used_mock_llm: boolean;
  used_real_llm: boolean;
  data_source?: string | null;
  warnings: string[];
  error_code?: string | null;
  error_type?: string | null;
  error_message?: string | null;
  retry_count: number;
  degraded: boolean;
  security_risk: string;
  security_events: SecurityEvent[];
  events: TraceEvent[];
  tool_calls: ToolCallTrace[];
}

export interface ApprovalRequest {
  approval_id: string;
  workflow_id: string;
  trace_id?: string | null;
  user_id?: string | null;
  request_type: string;
  target_id: string;
  reason: string;
  risk_level: string;
  proposed_action: string;
  status: string;
  created_at: string;
  expires_at: string;
  decided_at?: string | null;
  decided_by?: string | null;
  decision_reason?: string | null;
}

export interface CatalogSearchResponse {
  products: Product[];
  matched_count: number;
  query: string;
  source: string;
  retrieval_source?: string | null;
  warnings: string[];
  degraded: boolean;
}

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
  created_at: string;
  workflow_id?: string | null;
}

export interface ConversationTurnResponse {
  conversation_id: string;
  turn_index: number;
  assistant_message: string;
  query: string;
  intent: string;
  intent_source: "llm" | "rule";
  context: {
    category?: string | null;
    min_price?: number | null;
    max_price?: number | null;
  };
  workflow: WorkflowResponse;
}

export interface ConversationInfo {
  conversation_id: string;
  user_id: string;
  created_at: string;
  query: string;
  category?: string | null;
  min_price?: number | null;
  max_price?: number | null;
  num_items: number;
  hitl_demo: boolean;
  messages: ConversationMessage[];
}

export interface McpToolInfo {
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  required_capabilities: string[];
  data_scope: string;
  read_only: boolean;
}

export interface McpInfo {
  enabled: boolean;
  transport: string;
  user_id: string;
  tools: McpToolInfo[];
  note: string;
}
