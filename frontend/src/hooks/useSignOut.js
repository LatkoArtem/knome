import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { logout } from '../api'

/* A guest has no email and no password, so nobody can open the records after this: ask first. */
export function useSignOut() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const isGuest = useStore((s) => !s.userEmail && !s.isDemo)

  return () => {
    if (isGuest && !window.confirm(t('settings.logout_guest_confirm'))) return
    logout()
    navigate('/login')
  }
}
