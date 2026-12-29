import { Link, NavLink, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  BookOpen, Briefcase, CheckSquare, CreditCard, Dumbbell, Heart, House, LayoutDashboard, LogOut, MessageCircle,
  MoreHorizontal, NotebookPen, Plane, Scale, Settings, Target, Users, Wallet,
} from 'lucide-react'
import { useStore } from '../store'
import { useSignOut } from '../hooks/useSignOut'
import Language from './Language'
import Logo from './Logo'

const MAIN = [
  { to: '/', key: 'today', Icon: MessageCircle },
  { to: '/finance', key: 'finance', Icon: Wallet },
  { to: '/health', key: 'health', Icon: Heart },
  { to: '/learning', key: 'learning', Icon: BookOpen },
  { to: '/productivity', key: 'productivity', Icon: CheckSquare },
]

export const REST = [
  { to: '/dashboard', key: 'dashboard', Icon: LayoutDashboard },
  { to: '/workout', key: 'workout', Icon: Dumbbell },
  { to: '/reflection', key: 'reflection', Icon: NotebookPen },
  { to: '/goals', key: 'goals', Icon: Target },
  { to: '/relationships', key: 'relationships', Icon: Users },
  { to: '/career', key: 'career', Icon: Briefcase },
  { to: '/subscriptions', key: 'subscriptions', Icon: CreditCard },
  { to: '/net-worth', key: 'networth', Icon: Scale },
  { to: '/home', key: 'home', Icon: House },
  { to: '/trips', key: 'trips', Icon: Plane },
]

const inRest = (pathname) => pathname === '/more' || REST.some(({ to }) => to === pathname)

export function Sidebar() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const name = useStore((s) => s.userName || s.userEmail)
  const signOut = useSignOut()
  const item = ({ isActive }) => `nav-item ${isActive ? 'active' : ''}`

  return (
    <aside className="hidden lg:flex flex-col w-56 shrink-0 h-full border-r border-zinc-700 px-3 py-4">
      <Link to="/" className="px-3 mb-5 rounded-lg"><Logo /></Link>
      <nav aria-label={t('nav.main')} className="flex-1 space-y-1 overflow-y-auto">
        {MAIN.map(({ to, key, Icon }) => (
          <NavLink key={to} to={to} end className={item}><Icon className="w-5 h-5 shrink-0" />{t(`nav.${key}`)}</NavLink>
        ))}
        <NavLink to="/more" className={() => item({ isActive: inRest(pathname) })}>
          <MoreHorizontal className="w-5 h-5 shrink-0" />{t('nav.more')}
        </NavLink>
      </nav>
      <div className="space-y-1 border-t border-zinc-700 pt-3">
        <Language className="w-full !justify-start" />
        <NavLink to="/settings" className={item}><Settings className="w-5 h-5 shrink-0" />{t('nav.settings')}</NavLink>
        <button onClick={signOut} className="nav-item">
          <LogOut className="w-5 h-5 shrink-0" /><span className="truncate">{t('nav.sign_out')}{name && `: ${name}`}</span>
        </button>
      </div>
    </aside>
  )
}

export function TopBar() {
  const { t } = useTranslation()
  return (
    <header className="lg:hidden flex items-center h-14 shrink-0 px-4 border-b border-zinc-700">
      <Link to="/" className="mr-auto rounded-lg"><Logo /></Link>
      <Language />
      <Link to="/settings" aria-label={t('nav.settings')} className="btn-icon"><Settings className="w-5 h-5" /></Link>
    </header>
  )
}

export function BottomNav() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  return (
    <nav aria-label={t('nav.main')} className="lg:hidden grid grid-cols-6 h-16 shrink-0 border-t border-zinc-700 bg-zinc-950">
      {[...MAIN, { to: '/more', key: 'more', Icon: MoreHorizontal }].map(({ to, key, Icon }) => {
        const active = to === '/more' ? inRest(pathname) : pathname === to
        return (
          <Link key={to} to={to} aria-current={active ? 'page' : undefined}
            className={`flex flex-col items-center justify-center gap-1 text-[12px] leading-4 font-medium ${active ? 'text-blue-400' : 'text-zinc-400'}`}>
            <Icon className="w-5 h-5" />{t(`nav.${key}`)}
          </Link>
        )
      })}
    </nav>
  )
}
