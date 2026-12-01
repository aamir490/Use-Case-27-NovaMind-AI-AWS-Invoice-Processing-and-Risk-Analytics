import { useEffect } from 'react'
import { useToastStore } from '../../store'

export default function ToastNotifications() {
  const { toasts, removeToast } = useToastStore()
  useEffect(() => {
    const timers = toasts.map(toast => window.setTimeout(() => removeToast(toast.id), 6000))
    return () => timers.forEach(window.clearTimeout)
  }, [toasts, removeToast])
  return <div className="nm-toast-region" aria-live="polite" aria-label="Notifications">{toasts.map(toast => <div key={toast.id} className={`nm-toast nm-toast-${toast.tone}`} role={toast.tone === 'error' ? 'alert' : 'status'}><span className="nm-toast-icon" aria-hidden="true">{toast.tone === 'success' ? '✓' : toast.tone === 'error' ? '!' : 'i'}</span><p>{toast.message}</p><button type="button" onClick={() => removeToast(toast.id)} aria-label="Dismiss notification">×</button></div>)}</div>
}
