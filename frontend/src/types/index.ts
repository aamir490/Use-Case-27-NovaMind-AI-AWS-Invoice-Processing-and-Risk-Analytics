export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH'
export type ProcessingStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED'
export type AnomalySeverity = 'LOW' | 'MEDIUM' | 'HIGH'

export type AnomalyType =
  | 'MATH_ERROR'
  | 'DATE_INCONSISTENCY'
  | 'UNUSUAL_PRICE'
  | 'NON_STANDARD_FORMAT'
  | 'TAX_IRREGULARITY'
  | 'DUPLICATE_ITEM'
  | 'MISSING_FIELD'
  | 'OTHER'

export interface LineItem {
  item: string
  price: string
  quantity?: string
  bag_count?: string
  net_weight?: string
  unit_of_measure?: string
  unit_price?: string
  rate_basis?: string
  translated_item?: string
}

export interface Anomaly {
  type: AnomalyType
  severity: AnomalySeverity
  description: string
  field?: string | null
}

export interface RiskFinding extends Anomaly {
  source?: 'DETERMINISTIC' | 'AI' | 'AI_OBSERVATION'
}

export interface FinancialReconciliation {
  status?: string
  currency?: string
  amounts_minor?: Record<string, number | null>
  gst_components_minor?: Record<string, number | null>
  gstin?: { vendor?: string; customer?: string }
  derived_values?: Record<string, { value: number; provenance: string[] }>
  discrepancies?: { type: string; description: string; field?: string }[]
  line_checks?: { row_index?: number; status: string; line_total_minor?: number; expected_minor?: number; rate_basis?: string }[]
  checks_performed?: string[]
  review_reasons?: string[]
  check_coverage?: { applicable?: string[]; completed?: string[]; skipped?: string[]; insufficient?: string[] }
}

export interface RiskExplanation {
  score?: number
  level?: RiskLevel
  method?: string
  components?: { label?: string; points?: number; description?: string; type?: string; field?: string | null; source?: string }[]
}

export interface RiskAssessment {
  schema_version: number
  status: 'ASSESSED' | 'INSUFFICIENT_EVIDENCE' | 'UNAVAILABLE'
  coverage: 'COMPLETE' | 'PARTIAL' | 'UNASSESSED' | 'UNAVAILABLE'
  reference_date?: string | null
  checks_performed?: string[]
  applicable_checks?: string[]
  completed_checks?: string[]
  skipped_checks?: string[]
  insufficient_evidence_checks?: string[]
}

export interface OcrFieldConfidence {
  value_bps: number | null
  type_bps: number | null
  label_bps: number | null
  conflict: boolean
}

export interface OcrConfidence {
  schema_version: 1
  expense_document_count: number
  summary: Record<string, OcrFieldConfidence>
  line_items: Record<string, OcrFieldConfidence>[]
}

export interface CurrencyDetails {
  schema_version: 1
  code: 'INR' | 'USD' | 'UNKNOWN'
  status: 'RESOLVED' | 'UNKNOWN' | 'CONFLICT' | 'UNSUPPORTED' | 'LOW_CONFIDENCE'
  observed_codes: string[]
  trusted_codes: string[]
  ambiguous_markers: string[]
  review_reasons: string[]
  summary_minor: Record<string, number | null>
  line_item_price_minor: (number | null)[]
}

export interface AdvancedFieldEvidence extends OcrFieldConfidence {
  raw: string | null
}

export interface AdvancedInvoiceDetails {
  schema_version: 1
  status: 'EXTRACTED' | 'REVIEW_REQUIRED'
  summary: Record<string, AdvancedFieldEvidence>
  line_items: {
    group_index: number
    row_index: number
    legacy_row_index: number | null
    fields: Record<string, AdvancedFieldEvidence>
  }[]
  review_reasons: string[]
}

export interface QualityAssessment {
  schema_version: 1
  status: 'REVIEW_REQUIRED' | 'NO_FLAGS'
  threshold_bps: number
  issue_count: number
  issues: { code: string; field: string }[]
  issues_truncated: boolean
}

export type ReviewDecision = 'VERIFIED' | 'REJECTED'

export interface HumanReview {
  schema_version: 1 | '1'
  decision: ReviewDecision
  reviewer_sub: string
  reviewed_at: string
}

export interface Invoice {
  tenant_id: string
  invoice_id: string
  invoice_number?: string
  vendor_name?: string
  due_date?: string
  receipt_date?: string
  total_amount?: string
  subtotal?: string
  tax?: string
  currency?: string
  currency_details?: CurrencyDetails
  ocr_provider?: string
  document_context?: { country_hint?: string; currency_hint?: string; alternate_calendar_date?: string; alternate_calendar?: string; tax_registration_type?: string; tax_registration_number?: string }
  advanced_details?: AdvancedInvoiceDetails
  quality_assessment?: QualityAssessment
  human_review?: HumanReview
  status: ProcessingStatus
  risk_score?: number
  risk_level?: RiskLevel
  risk_assessment?: RiskAssessment
  line_items: LineItem[]
  anomalies: Anomaly[]
  confirmed_findings?: RiskFinding[]
  ai_observations?: RiskFinding[]
  financial_reconciliation?: FinancialReconciliation
  risk_explanation?: RiskExplanation
  ai_explanation?: string
  financial_summary?: string
  ai_commentary?: string
  ai_analysis_status?: 'AVAILABLE' | 'UNAVAILABLE'
  ai_confidence?: string
  ocr_confidence?: OcrConfidence
  s3_key?: string
  created_at: string
  processed_at?: string
  processing_time_ms?: number
}

export interface InvoiceStatus {
  invoice_id: string
  status: ProcessingStatus
  stage?: string
  risk_score?: number
  risk_level?: RiskLevel
  risk_assessment?: RiskAssessment
  processing_time_ms?: number
  error_message?: string
}

export interface InvoiceListResponse {
  items: Invoice[]
  count: number
  next_cursor?: string | null
}

export interface UploadUrlResponse {
  invoice_id: string
  job_id: string
  upload_url: string
  upload_fields: Record<string, string>
  s3_key: string
  expires_in: number
}

export interface AnalyticsSummary {
  total_invoices: number
  completed_invoices: number
  high_risk_count: number
  medium_risk_count: number
  low_risk_count: number
  average_risk_score: number | null
  assessed_invoice_count: number
  unassessed_invoice_count: number
  average_processing_time_ms: number
  currency_totals?: Record<'INR' | 'USD', { invoice_count: number; total_minor: number }>
}

export interface RiskTrendPoint {
  date: string
  avg_risk_score: number
  count: number
}

export interface VendorStat {
  vendor: string
  invoice_count: number
  avg_risk_score: number | null
}

export interface AnomalyTypeCount {
  type: string
  count: number
}

export interface FilterState {
  status?: ProcessingStatus | ''
  risk_level?: RiskLevel | ''
  from?: string
  to?: string
  cursor?: string
}
