import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { CircleAlert, X } from 'lucide-react'
import { useStore } from '../store'
import { undo } from '../records'

/* What happened to the last change: it was not saved, or a record is deleted and can be returned.
   A sheet has its own line about a failure, above the form, and then the toast of the page is hidden. `place`: where it stands, above the menu of a phone by default */
export default function Toast({ inSheet, place = 'fixed inset-x-4 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] lg:bottom-6' }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const { saveFailed, toast } = useStore()
  const hide = () => useStore.setState({ saveFailed: false })
  useEffect(hide, [pathname])

  return (
    <div className={`${place} ${inSheet ? '' : '[body:has(.sheet[open])_&]:hidden'} z-40 flex justify-center pointer-events-none`}>
      {saveFailed && !inSheet ? (
        <div role="alert" className="fade-in pointer-events-auto flex items-center gap-3 max-w-md pl-4 pr-1.5 py-1.5 rounded-2xl bg-ink text-page shadow-xl">
          <CircleAlert className="w-5 h-5 shrink-0" aria-hidden="true" />
          <p className="flex-1 py-1.5 text-sm">{t('error.not_saved')}</p>
          <button type="button" onClick={hide} aria-label={t('error.close')} className="btn w-10 px-0 hover:bg-page/15"><X className="w-4 h-4" strokeWidth={2.5} /></button>
        </div>
      ) : toast && (
        <div key={toast.id} role="status" className="fade-in pointer-events-auto flex items-center gap-2 max-w-md min-w-0 pl-4 pr-1.5 py-1.5 rounded-full bg-ink text-page shadow-xl">
          <p className="flex-1 min-w-0 truncate text-sm" title={toast.name}>{t('ui.deleted', { name: toast.name })}</p>
          <button type="button" onClick={() => undo(toast.id)} className="btn px-3 font-bold hover:bg-page/15">{t('ui.undo')}</button>
        </div>
      )}
    </div>
  )
}
