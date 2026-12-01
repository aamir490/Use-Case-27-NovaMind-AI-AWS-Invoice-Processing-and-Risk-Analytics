import { useState, FormEvent, useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { login, register, confirmRegistration } from '../services/auth'
import { getCurrentUser } from '../services/auth'
import { useAuthStore } from '../store'
import { branding } from '../config/branding'
import { useTheme } from '../hooks/useTheme'

type Mode = 'login' | 'register' | 'confirm'

export default function LoginPage() {
  const { theme, toggleTheme } = useTheme()
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { setUser, setAuthenticated, isAuthenticated } = useAuthStore()
  const navigate = useNavigate()

  // If already authenticated (session restored on load), go straight to dashboard
  useEffect(() => {
    if (isAuthenticated) navigate('/dashboard', { replace: true })
  }, [isAuthenticated, navigate])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      if (mode === 'login') {
        await login(email, password)
        const user = await getCurrentUser()
        setUser(user)
        setAuthenticated(true)
        navigate('/dashboard')
      } else if (mode === 'register') {
        await register(email, password)
        setMode('confirm')
      } else {
        await confirmRegistration(email, code)
        setMode('login')
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'An error occurred')
    } finally {
      setLoading(false)
    }
  }

  const titles: Record<Mode, string> = {
    login:    'Sign in to your account',
    register: 'Create your account',
    confirm:  'Verify your email',
  }

  return (
    <div className="nm-login">
      <button type="button" className="nm-small nm-login-theme" onClick={toggleTheme} aria-label="Toggle color theme">{theme === 'dark' ? 'Light' : 'Dark'} mode</button>
      <div className="nm-login-grid">
        {/* Logo */}
        <div className="nm-login-brand">
          <img className="nm-login-logo" src="/branding/novamind-logo.png" alt="NovaMind AI — Built By Aamir" />
          <h1 className="text-3xl font-bold">{branding.product}</h1>
          <p className="text-gray-600 text-sm mt-1">{branding.subtitleProduct}</p>
          <p className="text-gray-600 text-sm mt-1">{branding.poweredBy}</p>
          <p className="text-brand-700 text-sm font-bold mt-3">{branding.builder}</p>
          <div className="flex justify-center gap-4 mt-1">
            <a href={branding.links.github} target="_blank" rel="noopener noreferrer"
              className="text-brand-700 text-xs underline hover:text-brand-900 flex items-center gap-1">
              <svg className="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 24 24">
                <path d="M12 0C5.37 0 0 5.37 0 12c0 5.3 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61-.546-1.385-1.335-1.755-1.335-1.755-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23A11.52 11.52 0 0 1 12 5.803c1.02.005 2.047.138 3.006.404 2.29-1.552 3.297-1.23 3.297-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 21.795 24 17.295 24 12c0-6.63-5.37-12-12-12z"/>
              </svg>
              GitHub
            </a>
            <a href={branding.links.linkedin} target="_blank" rel="noopener noreferrer"
              className="text-brand-700 text-xs underline hover:text-brand-900 flex items-center gap-1">
              <svg className="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 24 24">
                <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 0 1-2.063-2.065 2.064 2.064 0 1 1 2.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/>
              </svg>
              LinkedIn
            </a>
          </div>
        </div>

        {/* Card */}
        <div className="nm-login-card card p-8">
          <h2 className="text-lg font-semibold text-gray-900 mb-6">{titles[mode]}</h2>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {/* Email */}
            {mode !== 'confirm' && (
              <div>
                <label className="label" htmlFor="email">Email address</label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  className="input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                />
              </div>
            )}

            {/* Password */}
            {mode !== 'confirm' && (
              <div>
                <label className="label" htmlFor="password">Password</label>
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  required
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'Min 8 chars, mixed case + symbol' : '••••••••'}
                />
                <button type="button" className="mt-2 text-xs font-medium text-brand-700" onClick={() => setShowPassword(v => !v)} aria-pressed={showPassword}>{showPassword ? 'Hide password' : 'Show password'}</button>
              </div>
            )}

            {/* Verification code */}
            {mode === 'confirm' && (
              <div>
                <p className="text-sm text-gray-600 mb-4">
                  We sent a 6-digit code to <strong>{email}</strong>. Enter it below.
                </p>
                <label className="label" htmlFor="code">Verification code</label>
                <input
                  id="code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  required
                  className="input text-center text-lg tracking-widest"
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                  placeholder="123456"
                />
              </div>
            )}

            {/* Error */}
            {error && (
              <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
                {error}
              </div>
            )}

            {/* Submit */}
            <button type="submit" disabled={loading} className="btn-primary w-full justify-center py-2.5">
              {loading ? 'Please wait…' : mode === 'login' ? 'Sign in' : mode === 'register' ? 'Create account' : 'Verify'}
            </button>
          </form>

          <Link to="/" className="nm-back-home">← Back to homepage</Link>
          {/* Toggle mode */}
          <div className="mt-6 text-center text-sm text-gray-500">
            {mode === 'login' ? (
              <>Don't have an account?{' '}
                <button className="text-brand-600 font-medium hover:underline" onClick={() => { setMode('register'); setError('') }}>
                  Sign up
                </button>
              </>
            ) : mode === 'register' ? (
              <>Already have an account?{' '}
                <button className="text-brand-600 font-medium hover:underline" onClick={() => { setMode('login'); setError('') }}>
                  Sign in
                </button>
              </>
            ) : (
              <button className="text-brand-600 font-medium hover:underline" onClick={() => { setMode('login'); setError('') }}>
                Back to sign in
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
