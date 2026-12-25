// Generated from FastAPI OpenAPI schema

export interface HealthResponse {
  status: string;
  app: string;
  database: string;
  dev_auth_bypass?: boolean;
}

export interface DashboardCounts {
  total_tasks: number;
  completed_tasks: number;
  documents: number;
  reports: number;
  conversations: number;
}

export interface ModelUsageToday {
  model: string;
  input_tokens: number;
  output_tokens: number;
}

export interface DashboardResponse {
  user_email: string;
  user_name: string | null;
  counts: DashboardCounts;
  tokens_today: ModelUsageToday[];
}

export interface ConversationResponse {
  id: string;
  title: string;
  mode: string;
  created_at: string;
  updated_at: string;
}

export interface CitationItem {
  index: number;
  chunk_id: string;
  document_id: string;
  document_name: string;
  page: number | null;
  excerpt: string;
  score: number;
}

export interface MessageResponse {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  citations?: CitationItem[] | null;
  created_at: string;
}

export interface DocumentResponse {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  status: string;
  content_hash: string;
  page_count: number | null;
  index_version: number;
  chunk_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChunkPreview {
  id: string;
  ordinal: number;
  page: number | null;
  text: string;
}

export interface DocumentDetailResponse extends DocumentResponse {
  chunks: ChunkPreview[];
}

export interface SearchHit {
  index: number;
  chunk_id: string;
  document_id: string;
  document_name: string;
  page: number | null;
  excerpt: string;
  score: number;
}

export interface SearchResponse {
  query: string;
  rewritten_query: string;
  hits: SearchHit[];
}

export interface ModelUsageSummary {
  model: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
}

export interface UsageResponse {
  today: ModelUsageSummary[];
  all_time: ModelUsageSummary[];
}

export interface CapabilitiesResponse {
  groq_configured: boolean;
  tavily_configured: boolean;
  models: Record<string, boolean>;
  primary_model: string;
  fast_model: string;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  retryable: boolean;
  requestId: string;
}

export type SubtaskAgent = 'research' | 'knowledge' | 'analysis';

export interface PlanSubtask {
  id: string;
  title: string;
  agent: SubtaskAgent;
  depends_on: string[];
  queries: string[];
}

export interface ResearchPlan {
  goal: string;
  subtasks: PlanSubtask[];
  needs_web: boolean;
  needs_documents: boolean;
  clarifying_question: string | null;
}

export interface SourceResponse {
  id: string;
  kind: string;
  chunk_id: string | null;
  url: string | null;
  title: string;
  excerpt: string;
  score: number | null;
  retrieved_at: string;
}

export interface ResearchEventResponse {
  sequence: number;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface ResearchTaskResponse {
  id: string;
  objective: string;
  plan: (ResearchPlan & { _findings?: Record<string, unknown> }) | null;
  status: string;
  tokens_used: number;
  estimated_tokens: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchTaskDetailResponse extends ResearchTaskResponse {
  sources: SourceResponse[];
  events: ResearchEventResponse[];
}

export interface AgentActivityItem {
  agent_name: string;
  role: string;
  model: string | null;
  status: string;
  current_task_id: string | null;
  current_task_objective: string | null;
  last_tool: string | null;
  last_error: string | null;
  started_at: string | null;
  updated_at: string | null;
  recent_logs: string[];
}

export interface AgentActivityResponse {
  agents: AgentActivityItem[];
  pipeline_edges: [string, string][];
}

export interface ReportResponse {
  id: string;
  task_id: string;
  title: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ReportDetailResponse extends ReportResponse {
  content_markdown: string;
}

export interface SettingsResponse {
  theme: 'dark' | 'light';
  reasoning_effort: 'low' | 'medium' | 'high';
  temperature: number;
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  min_score: number;
  route_models: Record<string, string>;
}

export interface DeleteDataResponse {
  deleted: boolean;
  message: string;
}
