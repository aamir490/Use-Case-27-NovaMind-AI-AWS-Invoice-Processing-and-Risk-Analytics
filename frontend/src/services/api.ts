import axios from 'axios'
import { getIdToken } from './auth'
import type {
  Invoice,
  InvoiceListResponse,
  InvoiceStatus,
  UploadUrlResponse,
  AnalyticsSummary,
  RiskTrendPoint,
  VendorStat,
  AnomalyTypeCount,
  FilterState,
  ReviewDecision,
  HumanReview,
} from '../types'

const BASE_URL = (import.meta as any).env?.VITE_API_URL?.replace(/\/$/, '') || ''

const apiClient = axios.create({ baseURL: BASE_URL })

// Attach JWT token to every request
apiClient.interceptors.request.use(async (config) => {
  try {
    const token = await getIdToken()
    if (token && token.length > 0) {
      config.headers.Authorization = `Bearer ${token}`
    }
  } catch {
    // Not authenticated — request goes out without Authorization header
  }
  return config
})

// Normalize errors so callers always get a useful message
apiClient.interceptors.response.use(
  (response) => response,
  (err) => {
    // Axios wraps non-2xx as errors — attach the status so callers can check it
    if (err.response) {
      // Server responded with an error status — not a network issue
      return Promise.reject(err)
    }
    // True network error (DNS, CORS block, timeout) — make it identifiable
    const networkErr = new Error(
      `Network error reaching API. Check your internet connection or API URL. (${err.message})`
    )
    ;(networkErr as any).isNetworkError = true
    return Promise.reject(networkErr)
  }
)

// ── Invoice endpoints ──────────────────────────────────────────────────────

export async function requestUploadUrl(filename: string, contentType: string): Promise<UploadUrlResponse> {
  const { data } = await apiClient.post('/invoices/upload-url', { filename, content_type: contentType })
  return data
}

export async function getInvoices(filters: FilterState = {}): Promise<InvoiceListResponse> {
  const params: Record<string, string> = {}
  if (filters.status)     params.status     = filters.status
  if (filters.risk_level) params.risk_level = filters.risk_level
  if (filters.from)       params.from       = filters.from
  if (filters.to)         params.to         = filters.to
  if (filters.cursor)     params.cursor     = filters.cursor
  const { data } = await apiClient.get('/invoices', { params })
  return data
}

export async function getInvoice(id: string): Promise<Invoice> {
  const { data } = await apiClient.get(`/invoices/${id}`)
  return data
}

export async function getInvoiceStatus(id: string): Promise<InvoiceStatus> {
  const { data } = await apiClient.get(`/invoices/${id}/status`)
  return data
}

export async function reviewInvoice(id: string, decision: ReviewDecision, processedAt: string): Promise<HumanReview> {
  const { data } = await apiClient.post(`/invoices/${encodeURIComponent(id)}/review`, {
    decision, processed_at: processedAt,
  })
  return data
}

export async function deleteInvoice(id: string): Promise<void> {
  await apiClient.delete(`/invoices/${id}`)
}

export interface AdminOperations {
  jobs: { total: number; pending: number; processing: number; completed: number; failed: number; deleted: number; deletion_pending: number; unknown: number }
  pending_reviews: number
  system_status: string
  llmops?: { request_count: number; tool_invocation_count: number; throttles: number; provider_failures: number; schema_validation_failures: number; estimated_cost_usd: number | null; cost_note: string }
}

export async function getAdminOperations(): Promise<AdminOperations> {
  const { data } = await apiClient.get('/admin/operations')
  return data
}

export interface AssistantReference { invoice_id: string; invoice_number?: string | null; vendor_name?: string | null; risk_level?: string | null; risk_score?: number | null; risk_coverage?: string }
export interface AssistantResponse { answer: string; references: AssistantReference[]; tools_used: string[]; estimated_cost_usd: number | null; cost_note: string }

export async function askAssistant(message: string, history: { role: 'user' | 'assistant'; content: string }[]): Promise<AssistantResponse> {
  const { data } = await apiClient.post('/assistant', { message, history })
  return data
}

// ── Analytics endpoints ────────────────────────────────────────────────────

export async function getAnalyticsSummary(): Promise<AnalyticsSummary> {
  const { data } = await apiClient.get('/analytics/summary')
  return data
}

export async function getRiskTrend(): Promise<{ trend: RiskTrendPoint[] }> {
  const { data } = await apiClient.get('/analytics/risk-trend')
  return data
}

export async function getVendorStats(): Promise<{ vendors: VendorStat[] }> {
  const { data } = await apiClient.get('/analytics/vendor-stats')
  return data
}

export async function getAnomalyTypes(): Promise<{ anomaly_types: AnomalyTypeCount[] }> {
  const { data } = await apiClient.get('/analytics/anomaly-types')
  return data
}
