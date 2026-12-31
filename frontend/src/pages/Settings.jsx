import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api, logout, sendChange } from '../api'
import { useSignOut } from '../hooks/useSignOut'
import Sheet from '../components/Sheet'
import { Page, Rows, Segmented } from '../components/ui'

const Line = ({ title, sub, children }) => (
  <li className="row py-3 flex-wrap sm:flex-nowrap">
    <span className="flex-1 min-w-[12rem]"><span className="block font-medium">{title}</span>{sub && <span className="block text-sm text-dim">{sub}</span>}</span>
    {children}
  </li>
)

export default function Settings() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const signOut = useSignOut()
  const { userId, userName, userEmail, isDemo, language, setLanguage } = useStore()
  const [exporting, setExporting] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const name = userName || userEmail?.split('@')[0] || 'Knome'

  const download = async () => {
    setExporting(true)
    const res = await api(`/user/export/${userId}`).catch(() => null)
    if (res?.ok) {
      const url = URL.createObjectURL(await res.blob())
      Object.assign(document.createElement('a'), { href: url, download: `knome_export_${userId.slice(0, 8)}.json` }).click()
      URL.revokeObjectURL(url)
    } else useStore.setState({ saveFailed: true })
    setExporting(false)
  }

  const erase = async () => {
    setDeleting(true)
    const ok = await sendChange('DELETE', `/user/delete/${userId}`)
    setDeleting(false)
    if (ok) { logout(); navigate('/login') }
  }

  return (
    <Page narrow title={t('settings.title')}>
      <div className="card flex items-center gap-4 p-4">
        <span aria-hidden="true" className="shrink-0 w-14 h-14 rounded-full bg-topic-soft text-topic text-xl font-bold flex items-center justify-center">{name[0].toUpperCase()}</span>
        <p className="min-w-0"><span className="block text-xl font-bold break-words">{name}</span><span className="block text-dim break-words">{userEmail || t(isDemo ? 'settings.demo' : 'settings.guest')}</span></p>
      </div>
      <Rows>
        <Line title={t('settings.lang_label')} sub={t('settings.lang_sub')}>
          <Segmented label={t('settings.lang_label')} options={[['en', 'English'], ['ua', 'Українська']]} value={language} onChange={setLanguage} className="w-full sm:w-64" />
        </Line>
      </Rows>
      <Rows>
        <Line title={t('settings.export_label')} sub={t('settings.export_sub')}>
          <button type="button" onClick={download} disabled={exporting} className="btn-soft">{t(exporting ? 'settings.export_loading' : 'settings.export_btn')}</button>
        </Line>
        <Line title={t('settings.logout_label')} sub={t(isDemo ? 'settings.logout_sub_demo' : userEmail ? 'settings.logout_sub' : 'settings.logout_sub_guest')}>
          <button type="button" onClick={signOut} className="btn-soft">{t('settings.logout_btn')}</button>
        </Line>
      </Rows>
      <Rows>
        <Line title={t('settings.delete_label')} sub={t('settings.delete_sub')}>
          <button type="button" onClick={() => setConfirm(true)} className="btn-soft text-bad">{t('settings.delete_btn')}</button>
        </Line>
      </Rows>
      {confirm && (
        <Sheet title={t('settings.delete_label')} onClose={() => setConfirm(false)}>
          {(close) => (
            <>
              <p className="px-1 pb-5">{t('settings.delete_confirm')}</p>
              <button type="button" onClick={erase} disabled={deleting} className="btn w-full min-h-12 bg-card text-bad font-bold">{t(deleting ? 'settings.delete_loading' : 'settings.delete_confirm_btn')}</button>
              <button type="button" onClick={close} className="btn w-full min-h-12 mt-2 bg-card">{t('settings.cancel')}</button>
            </>
          )}
        </Sheet>
      )}
    </Page>
  )
}
