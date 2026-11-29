/**
 * api.ts – Typed HTTP/SSE client calling core/api.py
 * Loan Management System – Agentic AI Frontend
 */

import axios, { AxiosInstance, AxiosRequestConfig } from "axios";

// ── Types ─────────────────────────────────────────────────────

export type LoanType = "personal" | "home" | "auto" | "business" | "student" | "refinance";

export type ApplicationStatus =
  | "draft" | "submitted" | "document_review" | "credit_check"
  | "underwriting" | "approved" | "conditionally_approved"
  | "rejected" | "withdrawn" | "disbursed" | "closed";

export type UserRole =
  | "borrower" | "loan_officer" | "underwriter"
  | "compliance_officer" | "loan_manager" | "admin";

export type ApprovalStatus = "pending" | "approved" | "rejected" | "timed_out" | "escalated";

export interface APIResponse<T = unknown> {
  success: boolean;
  message: string;
  data?: T;
  errors?: string[];
  request_id: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface LoanApplication {
  application_id: string;
  status: ApplicationStatus;
  loan_type: LoanType;
  requested_amount: number;
  loan_term_months: number;
  applicant_name: string;
  submitted_at: string;
  last_updated: string;
  risk_level?: string;
  credit_score?: number;
  dti_ratio?: number;
  ltv_ratio?: number;
  notes?: string;
}

export interface ApprovalItem {
  approval_id: string;
  action: string;
  description: string;
  requested_by: string;
  required_role: UserRole;
  created_at: string;
  expires_at?: string;
  context: Record<string, unknown>;
}

export interface AgentRunRequest {
  agent_name: string;
  task: string;
  context?: Record<string, unknown>;
  stream?: boolean;
}

export interface AgentRunResult {
  session_id: string;
  agent_name: string;
  success: boolean;
  result: unknown;
  total_steps: number;
  total_tokens: number;
  total_cost_usd: number;
  requires_approval: boolean;
  approval_id?: string;
  error?: string;
}

export interface AuditLog {
  event_id: string;
  action: string;
  resource_type: string;
  outcome: string;
  agent_name?: string;
  timestamp: string;
  details: Record<string, unknown>;
}

// ── API Client ────────────────────────────────────────────────

class LoanManagementAPIClient {
  private http: AxiosInstance;
  private token: string | null = null;

  constructor(baseURL: string = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1") {
    this.http = axios.create({
      baseURL,
      timeout: 30_000,
      headers: { "Content-Type": "application/json" },
    });

    // Attach auth token on every request
    this.http.interceptors.request.use((config) => {
      if (this.token) {
        config.headers.Authorization = `Bearer ${this.token}`;
      }
      return config;
    });

    // Global error handler
    this.http.interceptors.response.use(
      (res) => res,
      (err) => {
        if (err.response?.status === 401) {
          this.token = null;
          if (typeof window !== "undefined") {
            window.location.href = "/auth/login";
          }
        }
        return Promise.reject(err);
      }
    );
  }

  setToken(token: string): void {
    this.token = token;
    if (typeof window !== "undefined") {
      localStorage.setItem("lms_token", token);
    }
  }

  loadStoredToken(): void {
    if (typeof window !== "undefined") {
      this.token = localStorage.getItem("lms_token");
    }
  }

  // ── Auth ──────────────────────────────────────────────────

  async login(email: string, password: string): Promise<{ access_token: string }> {
    const { data } = await this.http.post<{ access_token: string }>("/auth/login", { email, password });
    this.setToken(data.access_token);
    return data;
  }

  async logout(): Promise<void> {
    this.token = null;
    if (typeof window !== "undefined") {
      localStorage.removeItem("lms_token");
    }
  }

  // ── Applications ──────────────────────────────────────────

  async listApplications(
    page: number = 1,
    pageSize: number = 20,
    statusFilter?: ApplicationStatus
  ): Promise<PaginatedResponse<LoanApplication>> {
    const { data } = await this.http.get<PaginatedResponse<LoanApplication>>("/applications", {
      params: { page, page_size: pageSize, status_filter: statusFilter },
    });
    return data;
  }

  async getApplication(applicationId: string): Promise<LoanApplication> {
    const { data } = await this.http.get<LoanApplication>(`/applications/${applicationId}`);
    return data;
  }

  async submitApplication(payload: unknown): Promise<APIResponse<{ session_id: string }>> {
    const { data } = await this.http.post<APIResponse<{ session_id: string }>>("/applications", payload);
    return data;
  }

  // ── Agents ────────────────────────────────────────────────

  async runAgent(request: AgentRunRequest): Promise<APIResponse<AgentRunResult>> {
    const { data } = await this.http.post<APIResponse<AgentRunResult>>("/agents/run", request);
    return data;
  }

  /**
   * Subscribe to a streaming agent run via SSE.
   * Calls onEvent for each parsed server-sent event.
   */
  streamAgent(
    agentName: string,
    task: string,
    onEvent: (event: Record<string, unknown>) => void,
    onError?: (err: Event) => void
  ): () => void {
    const params = new URLSearchParams({ agent_name: agentName, task });
    const url = `${this.http.defaults.baseURL}/agents/run/stream?${params}`;
    const es = new EventSource(url);

    es.onmessage = (e) => {
      try {
        onEvent(JSON.parse(e.data));
      } catch {
        // non-JSON frame; ignore
      }
    };

    if (onError) es.onerror = onError;

    // Return unsubscribe function
    return () => es.close();
  }

  // ── Approvals ─────────────────────────────────────────────

  async getPendingApprovals(): Promise<APIResponse<ApprovalItem[]>> {
    const { data } = await this.http.get<APIResponse<ApprovalItem[]>>("/approvals/pending");
    return data;
  }

  async decideApproval(
    approvalId: string,
    status: "approved" | "rejected",
    note?: string
  ): Promise<APIResponse> {
    const { data } = await this.http.post<APIResponse>(`/approvals/${approvalId}/decide`, {
      status,
      note,
    });
    return data;
  }

  // ── Audit ─────────────────────────────────────────────────

  async getAuditLogs(sessionId?: string, limit: number = 50): Promise<APIResponse<AuditLog[]>> {
    const { data } = await this.http.get<APIResponse<AuditLog[]>>("/audit/logs", {
      params: { session_id: sessionId, limit },
    });
    return data;
  }

  // ── Health ────────────────────────────────────────────────

  async health(): Promise<{ status: string; version: string }> {
    const { data } = await this.http.get<{ status: string; version: string }>("/health");
    return data;
  }
}

// Singleton export
export const apiClient = new LoanManagementAPIClient();
apiClient.loadStoredToken();

export default apiClient;
