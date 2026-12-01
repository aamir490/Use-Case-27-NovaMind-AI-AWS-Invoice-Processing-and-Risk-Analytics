import { useAnalyticsSummary } from '../../hooks/useAnalytics'

interface CardProps {
  label: string
  value: string | number
  sub?: string
  color?: string
}

function StatCard({ label, value, sub, color = 'text-gray-900' }: CardProps) {
  return (
    <div className="card nm-stat p-5">
      <p className="text-sm text-gray-500">{label}</p>
      <p className={`text-2xl font-bold mt-1 break-words ${color}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  )
}

export default function SummaryCards() {
  const { data, isLoading } = useAnalyticsSummary()

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="card p-5 animate-pulse">
            <div className="h-3 bg-gray-200 rounded w-24 mb-3" />
            <div className="h-8 bg-gray-200 rounded w-16" />
          </div>
        ))}
      </div>
    )
  }

  if (!data) return null

  const excluded = Math.max(0, data.completed_invoices - (data.currency_totals?.INR?.invoice_count ?? 0) - (data.currency_totals?.USD?.invoice_count ?? 0))
  const currencyTotal = (code: 'INR' | 'USD') => {
    const total = data.currency_totals?.[code]?.total_minor ?? 0
    return new Intl.NumberFormat(undefined, { style: 'currency', currency: code }).format(total / 100)
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4">
      <StatCard
        label="Total Invoices"
        value={data.total_invoices}
        sub={`${data.completed_invoices} completed`}
      />
      <StatCard
        label="High Risk"
        value={data.high_risk_count}
        sub="Require review"
        color={data.high_risk_count > 0 ? 'text-red-600' : 'text-gray-900'}
      />
      <StatCard
        label="Avg Risk Score"
        value={data.average_risk_score ?? 'Not assessed'}
        sub={`${data.assessed_invoice_count ?? 0} assessed · ${data.unassessed_invoice_count ?? 0} unassessed`}
        color={data.average_risk_score == null ? 'text-amber-700' : data.average_risk_score >= 70 ? 'text-red-600' : data.average_risk_score >= 30 ? 'text-yellow-600' : 'text-green-600'}
      />
      <StatCard
        label="Avg Processing"
        value={`${(data.average_processing_time_ms / 1000).toFixed(1)}s`}
        sub="End-to-end"
      />
      <StatCard label="Extracted INR total" value={currencyTotal('INR')} sub="Resolved extracted amounts · No FX · Not payment approval" />
      <StatCard label="Extracted USD total" value={currencyTotal('USD')} sub="Resolved extracted amounts · No FX · Not payment approval" />
      {excluded > 0 && <section className="col-span-full nm-warning-panel" role="status"><span className="nm-warning-icon" aria-hidden="true">!</span><div><h2>Currency totals notice</h2><p><strong>{excluded}</strong> completed invoice{excluded === 1 ? '' : 's'} excluded from currency totals because currency or amount is unresolved or unsupported.</p></div></section>}
    </div>
  )
}
