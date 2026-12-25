import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import { AuthService } from '../auth/auth.service';
import {
  AgentActivityResponse,
  CapabilitiesResponse,
  CitationItem,
  ConversationResponse,
  DashboardResponse,
  DeleteDataResponse,
  DocumentDetailResponse,
  DocumentResponse,
  HealthResponse,
  MessageResponse,
  ReportDetailResponse,
  ReportResponse,
  ResearchPlan,
  ResearchTaskDetailResponse,
  ResearchTaskResponse,
  SearchResponse,
  SettingsResponse,
  UsageResponse,
} from './api.types';

export interface StreamEvent {
  type: 'rate_limit_wait' | 'token' | 'error' | 'done';
  sequence: number;
  delta?: string;
  message?: string;
  reset_at?: string;
  code?: string;
  citations?: CitationItem[];
  cleaned_content?: string;
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly auth = inject(AuthService);
  private readonly baseUrl = environment.apiBaseUrl;

  getHealth(): Observable<HealthResponse> {
    return this.http.get<HealthResponse>(`${this.baseUrl}/api/health`);
  }

  getDashboard(): Observable<DashboardResponse> {
    return this.http.get<DashboardResponse>(`${this.baseUrl}/api/dashboard`);
  }

  getUsage(): Observable<UsageResponse> {
    return this.http.get<UsageResponse>(`${this.baseUrl}/api/usage`);
  }

  getCapabilities(): Observable<CapabilitiesResponse> {
    return this.http.get<CapabilitiesResponse>(`${this.baseUrl}/api/capabilities`);
  }

  listDocuments(): Observable<DocumentResponse[]> {
    return this.http.get<DocumentResponse[]>(`${this.baseUrl}/api/documents`);
  }

  uploadDocument(file: File): Observable<DocumentResponse> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<DocumentResponse>(`${this.baseUrl}/api/documents`, form);
  }

  getDocumentDetail(id: string): Observable<DocumentDetailResponse> {
    return this.http.get<DocumentDetailResponse>(`${this.baseUrl}/api/documents/${id}`);
  }

  reindexDocument(id: string): Observable<DocumentResponse> {
    return this.http.post<DocumentResponse>(`${this.baseUrl}/api/documents/${id}/reindex`, {});
  }

  deleteDocument(id: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/api/documents/${id}`);
  }

  searchDocuments(query: string, topK = 4): Observable<SearchResponse> {
    return this.http.post<SearchResponse>(`${this.baseUrl}/api/search`, {
      query,
      top_k: topK,
    });
  }

  listConversations(): Observable<ConversationResponse[]> {
    return this.http.get<ConversationResponse[]>(`${this.baseUrl}/api/conversations`);
  }

  createConversation(
    title = 'New Chat',
    mode: 'knowledge' | 'research' = 'knowledge',
  ): Observable<ConversationResponse> {
    return this.http.post<ConversationResponse>(`${this.baseUrl}/api/conversations`, {
      title,
      mode,
    });
  }

  renameConversation(id: string, title: string): Observable<ConversationResponse> {
    return this.http.patch<ConversationResponse>(`${this.baseUrl}/api/conversations/${id}`, {
      title,
    });
  }

  deleteConversation(id: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/api/conversations/${id}`);
  }

  listMessages(conversationId: string): Observable<MessageResponse[]> {
    return this.http.get<MessageResponse[]>(
      `${this.baseUrl}/api/conversations/${conversationId}/messages`,
    );
  }

  listResearchTasks(): Observable<ResearchTaskResponse[]> {
    return this.http.get<ResearchTaskResponse[]>(`${this.baseUrl}/api/research`);
  }

  createResearchTask(
    objective: string,
    useDocuments: boolean,
    useWeb: boolean,
  ): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research`, {
      objective,
      use_documents: useDocuments,
      use_web: useWeb,
    });
  }

  getResearchDetail(id: string): Observable<ResearchTaskDetailResponse> {
    return this.http.get<ResearchTaskDetailResponse>(`${this.baseUrl}/api/research/${id}`);
  }

  generateResearchPlan(id: string): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/plan`, null);
  }

  updateResearchPlan(id: string, plan: ResearchPlan): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/plan`, {
      plan,
    });
  }

  runResearchTask(id: string): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/run`, {});
  }

  pauseResearchTask(id: string): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/pause`, {});
  }

  cancelResearchTask(id: string): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/cancel`, {});
  }

  retryResearchTask(id: string): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/retry`, {});
  }

  approveResearchTask(id: string, approved: boolean): Observable<ResearchTaskResponse> {
    return this.http.post<ResearchTaskResponse>(`${this.baseUrl}/api/research/${id}/approve`, {
      approved,
    });
  }

  getAgentsActivity(): Observable<AgentActivityResponse> {
    return this.http.get<AgentActivityResponse>(`${this.baseUrl}/api/agents/activity`);
  }

  listReports(): Observable<ReportResponse[]> {
    return this.http.get<ReportResponse[]>(`${this.baseUrl}/api/reports`);
  }

  getReportDetail(id: string): Observable<ReportDetailResponse> {
    return this.http.get<ReportDetailResponse>(`${this.baseUrl}/api/reports/${id}`);
  }

  deleteReport(id: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/api/reports/${id}`);
  }

  exportReport(id: string, format: 'pdf' | 'markdown'): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/api/reports/${id}/export?format=${format}`, {
      responseType: 'blob',
    });
  }

  getSettings(): Observable<SettingsResponse> {
    return this.http.get<SettingsResponse>(`${this.baseUrl}/api/settings`);
  }

  updateSettings(payload: SettingsResponse): Observable<SettingsResponse> {
    return this.http.put<SettingsResponse>(`${this.baseUrl}/api/settings`, payload);
  }

  deleteAllData(): Observable<DeleteDataResponse> {
    return this.http.delete<DeleteDataResponse>(`${this.baseUrl}/api/data`);
  }

  async streamMessage(
    conversationId: string,
    content: string,
    signal: AbortSignal,
    onEvent: (event: StreamEvent) => void,
  ): Promise<void> {
    const token = this.auth.idToken();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
    };
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const res = await fetch(`${this.baseUrl}/api/conversations/${conversationId}/messages`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ content }),
      signal,
    });

    if (!res.ok || !res.body) {
      throw new Error(`Stream request failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() ?? '';

      for (const block of blocks) {
        const dataLine = block
          .split('\n')
          .find((line) => line.startsWith('data: '));
        if (!dataLine) {
          continue;
        }
        try {
          const parsed = JSON.parse(dataLine.slice(6)) as StreamEvent;
          onEvent(parsed);
        } catch {
          // Ignore malformed SSE frame.
        }
      }
    }
  }
}
