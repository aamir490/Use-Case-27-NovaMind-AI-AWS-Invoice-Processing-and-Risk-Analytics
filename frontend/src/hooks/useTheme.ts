import { useEffect, useState } from 'react'

type Theme = 'light' | 'dark'
// New preference key: start this design in dark mode, then respect the user's choice.
const KEY = 'novamind-theme-v2'
function initialTheme(): Theme {
  try { return localStorage.getItem(KEY) === 'light' ? 'light' : 'dark' }
  catch { return 'dark' }
}
export function initializeTheme() {
  document.documentElement.classList.toggle('dark', initialTheme() === 'dark')
}
export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    try { localStorage.setItem(KEY, theme) } catch { /* Theme still works for this page. */ }
  }, [theme])
  return { theme, toggleTheme: () => setTheme(value => value === 'dark' ? 'light' : 'dark') }
}
