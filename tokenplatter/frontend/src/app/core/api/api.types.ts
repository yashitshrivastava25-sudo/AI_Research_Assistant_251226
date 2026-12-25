// Generated from FastAPI OpenAPI schema

export interface HealthResponse {
  status: string;
  app: string;
  database: string;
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
