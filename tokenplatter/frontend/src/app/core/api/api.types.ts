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

export interface MessageResponse {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  created_at: string;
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
