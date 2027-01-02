import { lazy, Suspense, useEffect, useRef } from 'react'
import { BrowserRouter, HashRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useStore } from './store'
import { code } from './i18n'
import ErrorBoundary from './components/ErrorBoundary'
import { BottomNav, Sidebar, TopBar } from './components/Nav'
import Toast from './components/Toast'
import { topicOf } from './topics'
import Login from './pages/Login'

const PAGES = {
  '/': lazy(() => import('./pages/Today')),
  '/finance': lazy(() => import('./pages/Finance')),
  '/health': lazy(() => import('./pages/Health')),
  '/sleep': lazy(() => import('./pages/Sleep')),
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

/* Pages for a signed-in person: the menu around, the page scrolls inside */
function Shell({ children }) {
  const { pathname } = useLocation()
  const userId = useStore((s) => s.userId)
  const main = useRef(null)
  useEffect(() => { main.current?.scrollTo({ top: 0 }) }, [pathname])
  if (!userId) return <Navigate to="/login" replace />
  return (
    <div data-topic={topicOf(pathname)} className="flex flex-col lg:flex-row h-dvh">
      <TopBar />
      <Sidebar />
      <main ref={main} className="flex-1 min-w-0 min-h-0 overflow-y-auto overscroll-contain">{children}</main>
      <BottomNav />
      {/* On the main screen of a phone the field for a message has its own one, above it */}
      <div className={pathname === '/' ? 'max-lg:hidden' : 'contents'}><Toast /></div>
    </div>
  )
}

/* While a session is alive, "Back" from the first page leads here: the way in is the way home */
const Entrance = () => (useStore((s) => s.userId) ? <Navigate to="/" replace /> : <Login />)

function LanguageSync() {
  const { i18n } = useTranslation()
  const language = useStore((s) => s.language)
  useEffect(() => {
    i18n.changeLanguage(code(language))
    document.documentElement.lang = code(language)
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
            <Route path="/login" element={<Entrance />} />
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
