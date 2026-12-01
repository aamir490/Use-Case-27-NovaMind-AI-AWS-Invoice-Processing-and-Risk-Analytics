import { useState } from 'react'
import { useToastStore } from '../../store'

interface RefreshButtonProps {
  onRefresh?: () => Promise<unknown> | void
  isRefreshing?: boolean
  unavailableMessage?: string
  label?: string
}

export default function RefreshButton({ onRefresh, isRefreshing = false, unavailableMessage, label = 'Refresh data' }: RefreshButtonProps) {
  const [pending, setPending] = useState(false)
  const addToast = useToastStore(state => state.addToast)
  const busy = isRefreshing || pending
  const refresh = async () => {
    if (unavailableMessage) return addToast('info', unavailableMessage)
    if (!onRefresh || busy) return
    setPending(true)
    try { await onRefresh(); addToast('success', 'Data refresh completed.') }
    catch { addToast('error', 'Data refresh failed. Please try again.') }
    finally { setPending(false) }
  }
  return <button type="button" className="nm-refresh-button" onClick={() => void refresh()} disabled={busy} aria-label={busy ? 'Refreshing data' : unavailableMessage ? 'Refresh unavailable' : label} aria-busy={busy} title={unavailableMessage || label}><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className={busy ? 'animate-spin' : ''}><path strokeLinecap="round" strokeLinejoin="round" d="M20 11a8 8 0 1 0 2 5.3M20 4v7h-7" /></svg><span>{busy ? 'Refreshing' : 'Refresh'}</span></button>
}
