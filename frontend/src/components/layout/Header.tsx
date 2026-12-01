import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '../../store'
import { logout } from '../../services/auth'
import { useQueryClient } from '@tanstack/react-query'
import { useTheme } from '../../hooks/useTheme'
import { branding } from '../../config/branding'

export default function Header() {
  const { user, logout: clearStore } = useAuthStore()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { theme, toggleTheme } = useTheme()

  const handleLogout = async () => {
    await logout()
    queryClient.clear()
    clearStore()
    navigate('/')
  }

  return (
    <header className="nm-header bg-white dark:bg-slate-900 border-b border-gray-200 dark:border-slate-700 px-3 sm:px-6 py-4 flex flex-wrap gap-3 items-center justify-between shrink-0">
      <div className="flex items-center gap-2">
        <span className="text-sm font-semibold text-brand-700">{branding.product}<span className="hidden lg:inline"> · {branding.subtitleProduct}</span></span><span className="nm-header-credit">{branding.builder}</span>
        <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-700">
          Live
        </span>
      </div>

      <div className="flex items-center gap-4">
        <button onClick={toggleTheme} className="btn-secondary text-xs px-3 py-1.5" aria-label="Toggle color theme">{theme === 'dark' ? 'Light' : 'Dark'}</button>
        <div className="text-right">
          <p className="text-sm font-medium text-gray-900">{user?.groups?.includes('invoice-admins') ? 'Admin' : 'Workspace user'}</p>
          <p className="hidden sm:block text-xs text-gray-500">{user?.email}</p>
        </div>
        <button
          onClick={handleLogout}
          className="btn-secondary text-xs px-3 py-1.5"
          aria-label="Sign out"
        >
          Sign out
        </button>
      </div>
    </header>
  )
}
