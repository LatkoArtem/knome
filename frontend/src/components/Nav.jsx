import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { CalendarDays, ChevronLeft, Globe, LogOut, Settings } from 'lucide-react'
import { useStore } from '../store'
import { TOPICS, topicOf } from '../topics'
import { useSignOut } from '../hooks/useSignOut'
import Language from './Language'
import Logo from './Logo'

const SIDE = ['money', 'health', 'sleep', 'learning', 'workout', 'tasks', 'more']
const BOTTOM = ['money', 'health', 'tasks', 'more']

/* Which item of a menu a page belongs to: the pages that the menu does not name are under "More" */
const activeIn = (menu, pathname) => (pathname === '/' ? 'today' : menu.includes(topicOf(pathname)) ? topicOf(pathname) : 'more')

const items = (menu) => [['today', { to: '/', Icon: CalendarDays }], ...menu.map((topic) => [topic, TOPICS[topic]])]

export function Sidebar() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const name = useStore((s) => s.userName || s.userEmail)
  const signOut = useSignOut()
  const active = pathname === '/settings' ? 'settings' : activeIn(SIDE, pathname)
  const item = (on) => `flex items-center justify-start gap-3 w-full min-h-11 px-3 rounded-xl text-sm transition duration-150 ${on ? 'bg-card font-semibold text-ink' : 'font-medium text-dim hover:bg-fill hover:text-ink'}`

  return (
    <aside className="hidden lg:flex flex-col w-60 shrink-0 h-full px-3 py-5">
      <Link to="/" className="px-3 mb-5 self-start rounded-lg"><Logo /></Link>
      <nav aria-label={t('nav.main')} className="flex-1 min-h-0 -mx-1 px-1 space-y-0.5 overflow-y-auto">
        {items(SIDE).map(([topic, { to, Icon }]) => (
          <Link key={topic} to={to} data-topic={topic} aria-current={pathname === to ? 'page' : undefined} className={item(active === topic)}>
            <Icon className={`w-5 h-5 shrink-0 ${active === topic ? 'text-topic' : ''}`} strokeWidth={2.2} aria-hidden="true" />{t(`nav.${topic}`)}
          </Link>
        ))}
      </nav>
      <div className="pt-3 space-y-0.5">
        <Language className={item(false)}><Globe className="w-5 h-5 shrink-0" strokeWidth={2.2} aria-hidden="true" /></Language>
        <Link to="/settings" aria-current={active === 'settings' ? 'page' : undefined} className={item(active === 'settings')}><Settings className="w-5 h-5 shrink-0" strokeWidth={2.2} aria-hidden="true" />{t('nav.settings')}</Link>
        <button type="button" onClick={signOut} className={item(false)}>
          <LogOut className="w-5 h-5 shrink-0" strokeWidth={2.2} aria-hidden="true" /><span className="truncate" title={name}>{t('nav.sign_out')}{name && `: ${name}`}</span>
        </button>
      </div>
    </aside>
  )
}

export function TopBar() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const inner = activeIn(BOTTOM, pathname) === 'more' && pathname !== '/more'
  return (
    <header className="lg:hidden flex items-center h-12 shrink-0 pl-4 pr-2">
      {inner ? <Link to="/more" className="btn-text -ml-3 pl-1 mr-auto text-base font-medium gap-0.5 text-topic"><ChevronLeft className="w-6 h-6" aria-hidden="true" />{t('nav.more')}</Link>
        : <Link to="/" className="mr-auto rounded-lg min-h-10 inline-flex items-center"><Logo /></Link>}
      <Language />
      <Link to="/settings" aria-label={t('nav.settings')} className="btn-icon"><Settings className="w-[1.375rem] h-[1.375rem]" /></Link>
    </header>
  )
}

export function BottomNav() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const active = activeIn(BOTTOM, pathname)
  return (
    <nav aria-label={t('nav.main')} className="lg:hidden grid grid-cols-5 shrink-0 bg-card pb-[env(safe-area-inset-bottom)] shadow-[0_-.5px_0_var(--line)]">
      {items(BOTTOM).map(([topic, { to, Icon }]) => (
        <Link key={topic} to={to} data-topic={topic} aria-current={pathname === to ? 'page' : undefined}
          className={`flex flex-col items-center justify-center gap-0.5 h-14 text-[12px] leading-4 font-semibold transition duration-150 active:scale-95 ${active !== topic ? 'text-dim' : topic === 'more' ? 'text-ink' : 'text-topic'}`}>
          <Icon className="w-6 h-6" strokeWidth={active === topic ? 2.5 : 2} aria-hidden="true" />{t(`nav.${topic}`)}
        </Link>
      ))}
    </nav>
  )
}
