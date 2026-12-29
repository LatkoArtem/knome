import { lazy, Suspense, useEffect, useRef } from 'react'
import { BrowserRouter, HashRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { X } from 'lucide-react'
import { useStore } from './store'
import ErrorBoundary from './components/ErrorBoundary'
import { BottomNav, Sidebar, TopBar } from './components/Nav'
import Login from './pages/Login'

const PAGES = {
  '/': lazy(() => import('./pages/Today')),
  '/finance': lazy(() => import('./pages/Finance')),
  '/health': lazy(() => import('./pages/Health')),
  '/learning': lazy(() => import('./pages/Learning')),
  '/productivity': lazy(() => import('./pages/Productivity')),
  '/more': lazy(() => import('./pages/More')),
  '/dashboard': lazy(() => import('./pages/Dashboard')),
  '/workout': lazy(() => import('./pages/Workout')),
  '/reflection': lazy(() => import('./pages/Reflection')),
  '/relationships': lazy(() => import('./pages/Relationships')),
  '/career': lazy(() => import('./pages/Career')),
  '/goals': lazy(() => import('./pages/Goals')),
  '/subscriptions': lazy(() => import('./pages/Subscriptions')),
  '/net-worth': lazy(() => import('./pages/NetWorth')),
  '/home': lazy(() => import('./pages/Home')),
  '/trips': lazy(() => import('./pages/Trips')),
  '/settings': lazy(() => import('./pages/Settings')),
}
const Onboarding = lazy(() => import('./pages/Onboarding'))

// GitHub Pages answers only one address, so the demo keeps the page after the #
const Router = import.meta.env.VITE_DEMO ? HashRouter : BrowserRouter

/* The last change was not saved. Hidden by the next try, by the button or on another page */
function SaveError() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const failed = useStore((s) => s.saveFailed)
  const hide = () => useStore.setState({ saveFailed: false })
  useEffect(hide, [pathname])
  if (!failed) return null
  return (
    <div role="alert" className="fixed top-4 inset-x-4 z-50 max-w-md mx-auto flex items-start gap-3 pl-4 pr-2 py-2 rounded-xl bg-red-950 border border-red-500 text-sm text-red-200">
      <p className="flex-1 py-2">{t('error.not_saved')}</p>
      <button onClick={hide} aria-label={t('error.close')} className="btn-icon"><X className="w-4 h-4" /></button>
    </div>
  )
}

/* Pages for a signed-in person: the menu around, the page scrolls inside */
function Shell({ children }) {
  const { pathname } = useLocation()
  const userId = useStore((s) => s.userId)
  const main = useRef(null)
  useEffect(() => { main.current?.scrollTo({ top: 0 }) }, [pathname])
  if (!userId) return <Navigate to="/login" replace />
  return (
    <div className="flex flex-col lg:flex-row h-dvh">
      <TopBar />
      <Sidebar />
      <main ref={main} className="flex-1 min-w-0 min-h-0 overflow-y-auto">{children}</main>
      <BottomNav />
      <SaveError />
    </div>
  )
}

function LanguageSync() {
  const { i18n } = useTranslation()
  const language = useStore((s) => s.language)
  useEffect(() => {
    i18n.changeLanguage(language)
    document.documentElement.lang = language === 'ua' ? 'uk' : 'en'
  }, [language, i18n])
  return null
}

export default function App() {
  return (
    <ErrorBoundary>
      <Router>
        <LanguageSync />
        <Suspense fallback={null}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/onboarding" element={<Onboarding />} />
            {Object.entries(PAGES).map(([path, Page]) => (
              <Route key={path} path={path} element={<Shell><Suspense fallback={null}><Page /></Suspense></Shell>} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </Router>
    </ErrorBoundary>
  )
}
