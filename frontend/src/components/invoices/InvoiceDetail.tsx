import { useNavigate } from 'react-router-dom'
import { format } from 'date-fns'
import { useInvoice, useDeleteInvoice, useReviewInvoice } from '../../hooks/useInvoices'
import { RiskBadge, StatusBadge } from './RiskBadge'
import type { AdvancedFieldEvidence, Anomaly, ReviewDecision } from '../../types'

const ANOMALY_ICONS: Record<string, string> = {
  MATH_ERROR:           '🧮',
  DATE_INCONSISTENCY:   '📅',
  UNUSUAL_PRICE:        '💰',
  NON_STANDARD_FORMAT:  '📄',
  TAX_IRREGULARITY:     '🏛️',
  DUPLICATE_ITEM:       '🔁',
  MISSING_FIELD:        '❓',
  OTHER:                '⚠️',
}

interface Props { id: string }

export default function InvoiceDetail({ id }: Props) {
  const { data: invoice, isLoading, isError } = useInvoice(id)
  const deleteMutation = useDeleteInvoice()
  const reviewMutation = useReviewInvoice()
  const navigate = useNavigate()

  const handleDelete = async () => {
    if (!window.confirm('Request permanent deletion of this invoice? Background cleanup cannot be undone.')) return
    try {
      await deleteMutation.mutateAsync(id)
      window.alert('Deletion request accepted. The invoice is removed from the list; background cleanup is pending or complete.')
      navigate('/invoices')
    } catch {
      window.alert('Deletion could not be confirmed. Please retry or contact support.')
    }
  }

  if (isLoading) return (
    <div className="flex items-center justify-center h-64 text-gray-500 text-sm">Loading invoice…</div>
  )
  if (isError || !invoice) return (
    <div role="alert" className="flex items-center justify-center h-64 text-red-500 text-sm">
      Invoice not found or failed to load.
    </div>
  )

  const quality = invoice.quality_assessment
  const context = invoice.document_context
  const review = invoice.human_review
  const assessment = invoice.risk_assessment
  const assessed = assessment?.status === 'ASSESSED'
  const rowEvidence = (index: number): Record<string, AdvancedFieldEvidence> => invoice.advanced_details?.line_items.find(row => row.legacy_row_index === index)?.fields || {}
  const summaryEvidence = invoice.advanced_details?.summary || {}
  const canReview = invoice.status === 'COMPLETED' && quality?.status === 'REVIEW_REQUIRED'
    && !!invoice.processed_at && !review
  const busy = deleteMutation.isPending || reviewMutation.isPending
  const handleReview = async (decision: ReviewDecision) => {
    if (!canReview || busy || !invoice.processed_at) return
    const prompt = decision === 'VERIFIED'
      ? 'Confirm that you compared the extracted evidence with your original invoice and verified the extraction. This does not approve payment. This decision cannot be changed.'
      : 'Confirm that the extracted evidence is unreliable. This decision cannot be changed.'
    if (!window.confirm(prompt)) return
    try {
      await reviewMutation.mutateAsync({ id, decision, processedAt: invoice.processed_at })
    } catch {
      // The mutation exposes a visible error; the invoice query is refreshed.
    }
  }

  const score = assessed ? invoice.risk_score ?? 0 : 0
  const scoreColor = score >= 70 ? 'text-red-600' : score >= 30 ? 'text-yellow-600' : 'text-green-600'
  const ringColor  = score >= 70 ? '#ef4444'     : score >= 30 ? '#f59e0b'          : '#22c55e'

  return (
    <div className="space-y-6">
      {/* Header row */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-2xl font-bold text-gray-900">
              {invoice.invoice_number || invoice.invoice_id}
            </h1>
            <StatusBadge status={invoice.status} />
            <RiskBadge level={assessed ? invoice.risk_level : undefined} score={assessed ? invoice.risk_score : undefined} showScore />
          </div>
          <p className="text-sm text-gray-500 mt-1">{invoice.vendor_name || 'Unknown vendor'}</p>
        </div>
        <button
          className="btn-danger text-xs"
          onClick={handleDelete}
          disabled={busy}
          aria-label="Delete invoice"
        >
          {deleteMutation.isPending ? 'Deleting…' : 'Delete'}
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: invoice metadata */}
        <div className="lg:col-span-2 space-y-6">

          <section className="card p-5 space-y-3" aria-label="Extraction quality and human review">
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">Extraction quality</h2>
            <p className="text-sm font-medium">{quality ? quality.status.replace(/_/g, ' ') : 'NOT ASSESSED'}</p>
            <p className="text-sm text-gray-600">Extraction review is separate from fraud risk and payment approval.</p>
            {quality && (
              <>
                <p className="text-xs text-gray-500">{quality.issue_count} quality issue(s)</p>
                <ul className="space-y-1 text-sm text-gray-700">
                  {quality.issues.map((issue, index) => (
                    <li key={index}>{issue.field}: {issue.code.replace(/_/g, ' ')}</li>
                  ))}
                </ul>
                {quality.issues_truncated && <p className="text-sm text-amber-700">Additional issues are not listed. Review the complete original.</p>}
              </>
            )}
            {invoice.advanced_details && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">Advanced extracted evidence</summary>
                <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(invoice.advanced_details, null, 2)}</pre>
              </details>
            )}
            {review ? (
              <p role="status" className="text-sm font-medium">Review: {review.decision} | {review.reviewed_at}</p>
            ) : canReview ? (
              <>
                <p className="text-sm text-gray-600">Compare all extracted fields with your own original invoice before recording an irreversible review.</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="rounded bg-green-700 px-3 py-2 text-sm text-white disabled:opacity-50" disabled={busy} onClick={() => void handleReview('VERIFIED')}>Verify extraction</button>
                  <button type="button" className="rounded bg-red-700 px-3 py-2 text-sm text-white disabled:opacity-50" disabled={busy} onClick={() => void handleReview('REJECTED')}>Reject extraction</button>
                </div>
              </>
            ) : null}
            {reviewMutation.isPending && <p role="status" className="text-sm">Recording review...</p>}
            {reviewMutation.isError && <p role="alert" className="text-sm text-red-700">Review could not be confirmed. Check the refreshed invoice before retrying.</p>}
          </section>

          {/* Key fields */}
          <section className="card p-5">
            <h2 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide">Invoice Details</h2>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
              {[
                ['Invoice Number', invoice.invoice_number],
                ['Vendor',         invoice.vendor_name],
                ['Receipt Date',   invoice.receipt_date],
                ['Due Date',       invoice.due_date],
                ['Extracted total amount (not approved payable)', invoice.total_amount],
                ['Extracted aggregate tax', invoice.tax],
                ['Extracted subtotal', invoice.subtotal],
                ['Extracted discount', summaryEvidence.discount?.raw],
                ['Extracted shipping', summaryEvidence.shipping?.raw],
                ['Extracted service charge', summaryEvidence.service_charge?.raw],
                ['Extracted rounding adjustment', summaryEvidence.rounding?.raw],
                ['Extracted tax rate', summaryEvidence.tax_rate?.raw],
                ['Currency',       invoice.currency],
                ['Currency hint (unverified)', context?.currency_hint],
                ['Country hint (unverified)', context?.country_hint === 'NP' ? 'Nepal' : context?.country_hint === 'IN' ? 'India' : context?.country_hint === 'US' ? 'United States' : context?.country_hint],
                ['Miti (alternate calendar)', context?.alternate_calendar_date],
                ['VAT registration (extracted)', context?.tax_registration_number],
              ].map(([label, value]) => (
                <div key={label as string}>
                  <dt className="text-xs text-gray-500">{label}</dt>
                  <dd className="text-sm font-medium text-gray-900 mt-0.5">{value || '—'}</dd>
                </div>
              ))}
              {invoice.processing_time_ms && (
                <div>
                  <dt className="text-xs text-gray-500">Processing Time</dt>
                  <dd className="text-sm font-medium text-gray-900 mt-0.5">
                    {(invoice.processing_time_ms / 1000).toFixed(1)}s
                  </dd>
                </div>
              )}
              {invoice.processed_at && (
                <div>
                  <dt className="text-xs text-gray-500">Processed At</dt>
                  <dd className="text-sm font-medium text-gray-900 mt-0.5">
                    {format(new Date(invoice.processed_at), 'MMM d, yyyy HH:mm')}
                  </dd>
                </div>
              )}
            </dl>
          </section>

          {/* Line items */}
          {invoice.line_items.length > 0 && (
            <section className="card overflow-hidden">
              <div className="px-5 py-4 border-b border-gray-100">
                <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">Line Items</h2>
              </div>
              <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-5 py-2 text-left text-xs text-gray-500 font-medium">Item</th>
                    <th className="px-5 py-2 text-left text-xs text-gray-500 font-medium">Qty / bags</th>
                    <th className="px-5 py-2 text-left text-xs text-gray-500 font-medium">Weight</th>
                    <th className="px-5 py-2 text-left text-xs text-gray-500 font-medium">Unit rate / basis</th>
                    <th className="px-5 py-2 text-right text-xs text-gray-500 font-medium">Line total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {invoice.line_items.map((li, i) => (
                    <tr key={i}>
                      <td className="px-5 py-2.5 text-gray-900">{li.item || '—'}{(li.translated_item || rowEvidence(i).translated_item?.raw) && <span className="mt-1 block text-xs text-gray-500">Printed translation: {li.translated_item || rowEvidence(i).translated_item?.raw}</span>}</td>
                      <td className="px-5 py-2.5 text-gray-600">{li.quantity || rowEvidence(i).quantity?.raw || '—'}{(li.bag_count || rowEvidence(i).bag_count?.raw) ? ` · ${li.bag_count || rowEvidence(i).bag_count?.raw} bags` : ''}</td>
                      <td className="px-5 py-2.5 text-gray-600">{li.net_weight || rowEvidence(i).net_weight?.raw || '—'}{(li.unit_of_measure || rowEvidence(i).unit_of_measure?.raw) ? ` ${li.unit_of_measure || rowEvidence(i).unit_of_measure?.raw}` : ''}</td>
                      <td className="px-5 py-2.5 text-gray-600">{li.unit_price || rowEvidence(i).unit_price?.raw || '—'}{(li.rate_basis || rowEvidence(i).rate_basis?.raw) ? ` · ${li.rate_basis || rowEvidence(i).rate_basis?.raw}` : ''}</td>
                      <td className="px-5 py-2.5 text-right text-gray-900 font-medium">{li.price || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            </section>
          )}

          {/* Anomalies */}
          {invoice.anomalies.length > 0 && !invoice.confirmed_findings?.length && !invoice.ai_observations?.length && (
            <section className="card p-5">
              <h2 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide">
                Reported signals (including unconfirmed AI observations) ({invoice.anomalies.length})
              </h2>
              <ul className="space-y-3" aria-label="Detected anomalies">
                {invoice.anomalies.map((anomaly: Anomaly, i) => (
                  <li key={i} className={`p-3 rounded-lg border ${
                    anomaly.severity === 'HIGH'   ? 'bg-red-50 border-red-200' :
                    anomaly.severity === 'MEDIUM' ? 'bg-yellow-50 border-yellow-200' :
                    'bg-gray-50 border-gray-200'
                  }`}>
                    <div className="flex items-start gap-3">
                      <span className="text-lg" aria-hidden="true">
                        {ANOMALY_ICONS[anomaly.type] || '⚠️'}
                      </span>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-semibold text-gray-700">{anomaly.type.replace(/_/g, ' ')}</span>
                          <span className={`text-xs font-medium px-1.5 py-0.5 rounded ${
                            anomaly.severity === 'HIGH'   ? 'bg-red-100 text-red-700' :
                            anomaly.severity === 'MEDIUM' ? 'bg-yellow-100 text-yellow-700' :
                            'bg-gray-100 text-gray-600'
                          }`}>
                            {anomaly.severity}
                          </span>
                          {anomaly.field && (
                            <span className="text-xs text-gray-400">• {anomaly.field}</span>
                          )}
                        </div>
                        <p className="text-sm text-gray-700 mt-0.5">{anomaly.description}</p>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {(invoice.financial_reconciliation || invoice.confirmed_findings?.length || invoice.ai_observations?.length) && (
            <section className="card p-5 space-y-5">
              <div>
                <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">Reconciliation & GST evidence</h2>
                {invoice.financial_reconciliation ? <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
                  <p><span className="text-gray-500">Status: </span>{invoice.financial_reconciliation.status || '—'}</p>
                  <p><span className="text-gray-500">Currency: </span>{invoice.financial_reconciliation.currency || '—'}</p>
                  <p><span className="text-gray-500">Vendor GSTIN evidence: </span>{summaryEvidence.vendor_gstin?.raw || 'Unavailable'}</p>
                  <p><span className="text-gray-500">Vendor GSTIN validation: </span>{invoice.financial_reconciliation.gstin?.vendor || '—'}</p>
                  <p><span className="text-gray-500">Customer GSTIN evidence: </span>{summaryEvidence.customer_gstin?.raw || 'Unavailable'}</p>
                  <p><span className="text-gray-500">Customer GSTIN validation: </span>{invoice.financial_reconciliation.gstin?.customer || '—'}</p>
                  <p><span className="text-gray-500">Raw aggregate tax: </span>{invoice.tax || 'Missing'}</p>
                  <p><span className="text-gray-500">Derived aggregate tax: </span>{invoice.financial_reconciliation.derived_values?.tax_minor ? `${(invoice.financial_reconciliation.derived_values.tax_minor.value / 100).toFixed(2)} (${invoice.financial_reconciliation.derived_values.tax_minor.provenance.join(' + ')})` : 'Not derived'}</p>
                </div> : null}
                {invoice.financial_reconciliation?.gst_components_minor && Object.keys(invoice.financial_reconciliation.gst_components_minor).length > 0 && <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">{Object.entries(invoice.financial_reconciliation.gst_components_minor).map(([name, value]) => <div key={name}><dt className="text-xs uppercase text-gray-500">{name}</dt><dd className="font-medium">Raw: {summaryEvidence[name]?.raw || 'Unavailable'} · Normalized: {value == null ? 'Unavailable' : (value / 100).toFixed(2)}</dd></div>)}</dl>}
                {invoice.financial_reconciliation?.discrepancies?.length ? <ul className="mt-3 space-y-2">{invoice.financial_reconciliation.discrepancies.map((item, index) => <li key={`${item.type}-${index}`} className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900"><strong>Review required:</strong> {item.description}</li>)}</ul> : null}
                {invoice.financial_reconciliation?.line_checks?.length ? <div className="mt-4"><h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Line calculation checks</h3><ul className="mt-2 space-y-2">{invoice.financial_reconciliation.line_checks.map((item, index) => <li key={`${item.row_index}-${index}`} className="rounded-lg border border-gray-200 p-3 text-sm"><strong>Row {(item.row_index ?? index) + 1}: {item.status.replace(/_/g, ' ')}</strong>{item.rate_basis ? ` · ${item.rate_basis}` : ''}{item.expected_minor != null ? ` · expected ${(item.expected_minor / 100).toFixed(2)}` : ''}{item.line_total_minor != null ? ` · extracted ${(item.line_total_minor / 100).toFixed(2)}` : ''}</li>)}</ul></div> : null}
                {invoice.financial_reconciliation?.check_coverage?.insufficient?.length ? <p className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Evidence limitations: {invoice.financial_reconciliation.check_coverage.insufficient.map(item => item.replace(/_/g, ' ')).join(', ')}.</p> : null}
              </div>
              {invoice.confirmed_findings?.length ? <div><h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Confirmed deterministic findings</h3><ul className="mt-2 space-y-2">{invoice.confirmed_findings.map((item, index) => <li key={`${item.type}-${index}`} className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900"><strong>{item.severity}</strong> · {item.description}</li>)}</ul></div> : null}
              {invoice.ai_observations?.length ? <div><h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">AI observations (unconfirmed)</h3><ul className="mt-2 space-y-2">{invoice.ai_observations.map((item, index) => <li key={`${item.type}-${index}`} className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900"><strong>{item.severity}</strong> · {item.description}</li>)}</ul></div> : null}
            </section>
          )}

          {(invoice.financial_summary || invoice.ai_explanation || invoice.ai_analysis_status === 'UNAVAILABLE') && (
            <section className="card p-5">
              <h2 className="text-sm font-semibold text-gray-700 mb-3 uppercase tracking-wide">Deterministic financial assessment</h2>
              <p className="text-sm text-gray-700 leading-relaxed">{invoice.financial_summary || invoice.ai_explanation || 'Deterministic financial summary unavailable for this legacy record.'}</p>
              {invoice.ai_analysis_status === 'UNAVAILABLE' && <p className="mt-2 text-xs text-amber-700">Optional AI commentary was unavailable; deterministic processing continued.</p>}
            </section>
          )}
        </div>

        {/* Right: risk score gauge */}
        <div className="space-y-4">
          <section className="card p-5 flex flex-col items-center">
            <h2 className="text-sm font-semibold text-gray-700 mb-4 uppercase tracking-wide self-start">Risk Score</h2>
            {!assessed ? <div className="flex h-36 w-36 flex-col items-center justify-center rounded-full border-8 border-amber-200 bg-amber-50 text-center"><strong className="text-amber-800">Unassessed</strong><span className="mt-1 px-4 text-xs text-amber-700">Insufficient deterministic evidence</span></div> : <div className="relative w-36 h-36 flex items-center justify-center">
              <svg className="absolute inset-0 w-full h-full -rotate-90" viewBox="0 0 120 120" aria-hidden="true">
                <circle cx="60" cy="60" r="50" fill="none" stroke="#e5e7eb" strokeWidth="10" />
                <circle
                  cx="60" cy="60" r="50" fill="none"
                  stroke={ringColor}
                  strokeWidth="10"
                  strokeLinecap="round"
                  strokeDasharray={`${(score / 100) * 314} 314`}
                  style={{ transition: 'stroke-dasharray 0.8s ease' }}
                />
              </svg>
              <div className="text-center">
                <span className={`text-4xl font-bold ${scoreColor}`}>{score}</span>
                <span className="text-xs text-gray-400 block">/ 100</span>
              </div>
            </div>}
            <div className="mt-3"><RiskBadge level={assessed ? invoice.risk_level : undefined} /></div>
            <p className="mt-2 text-center text-xs text-gray-500">Coverage: {assessment?.coverage || 'Unavailable for legacy record'}</p>
          </section>

          <section className="card p-4 space-y-2 text-sm">
            <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Processing Info</h2>
            <div className="flex justify-between">
              <span className="text-gray-500">Invoice ID</span>
              <span className="font-mono text-xs text-gray-700 truncate max-w-[120px]">{invoice.invoice_id}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Status</span>
              <StatusBadge status={invoice.status} />
            </div>
            {invoice.processing_time_ms && (
              <div className="flex justify-between">
                <span className="text-gray-500">Duration</span>
                <span className="text-gray-700">{(invoice.processing_time_ms / 1000).toFixed(1)}s</span>
              </div>
            )}
          </section>
          {invoice.risk_explanation?.components?.length ? <section className="card p-4"><h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Risk score breakdown</h2><ul className="mt-3 space-y-2 text-sm">{invoice.risk_explanation.components.map((item, index) => <li key={index} className="flex justify-between gap-2"><span>{item.label || item.description || [item.type?.replace(/_/g, ' '), item.field, item.source === 'AI_OBSERVATION' ? 'AI observation' : undefined].filter(Boolean).join(' · ') || 'Risk signal'}</span><strong>{item.points ?? 0}</strong></li>)}</ul></section> : null}
        </div>
      </div>
    </div>
  )
}
