import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { X } from 'lucide-react'
import { useStore } from '../store'
import Toast from './Toast'

const sheetsOpen = () => window.history.state?.sheet ?? 0

/* A dialog: from the bottom on a phone, in the middle of a wide screen. The browser keeps the focus inside and closes it with Esc.
   An open sheet has its own entry in the history, so the button or the gesture "Back" closes the sheet and the page stays.
   `children` may be a function: it gets `close`, which plays the movement back before the sheet is gone */
export default function Sheet({ title, topic, wide, onClose, head, children }) {
  const { t } = useTranslation()
  const dialog = useRef(null)
  const drag = useRef(null)
  const level = useRef(0) // one sheet may open another
  const titleId = useId()
  const saveFailed = useStore((s) => s.saveFailed)
  const close = () => dialog.current?.close()
  const closed = () => {
    if (sheetsOpen() >= level.current) window.history.back() // it was closed by its own button: its entry goes too
    useStore.setState({ saveFailed: false }) // the person has seen it in the form
    setTimeout(onClose, 340)
  }

  useEffect(() => {
    const back = () => { if (sheetsOpen() < level.current) close() }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  useEffect(() => {
    if (dialog.current.open) return
    dialog.current.showModal()
    level.current = sheetsOpen() + 1
    window.history.pushState({ ...window.history.state, sheet: level.current }, '')
    // With a mouse the first field is ready for typing; on a phone the keyboard would cover the form
    if (matchMedia('(hover: hover)').matches) dialog.current.querySelector('input, textarea')?.focus()
  }, [])

  // The header can be pulled down with a finger
  const pull = {
    onPointerDown: (e) => { if (e.pointerType !== 'mouse' && !e.target.closest('button')) { drag.current = { y: e.clientY, time: e.timeStamp }; e.currentTarget.setPointerCapture(e.pointerId) } },
    onPointerMove: (e) => {
      if (!drag.current) return
      dialog.current.style.transition = 'none'
      dialog.current.style.transform = `translateY(${Math.max(e.clientY - drag.current.y, 0)}px)`
    },
    onPointerUp: (e) => {
      if (!drag.current) return
      const way = e.clientY - drag.current.y
      const fast = way / (e.timeStamp - drag.current.time) > 0.6
      drag.current = null
      dialog.current.style.transition = dialog.current.style.transform = ''
      if (way > 120 || (way > 24 && fast)) close()
    },
    onPointerCancel: () => { drag.current = null; dialog.current.style.transition = dialog.current.style.transform = '' },
  }

  return (
    <dialog ref={dialog} data-topic={topic} aria-labelledby={titleId} className={`sheet ${wide ? 'wide' : ''}`}
      onClose={(e) => { if (e.target === dialog.current) closed() }}
      onClick={(e) => { if (e.target === dialog.current) close() }}>
      <div {...pull} className="shrink-0 touch-none">
        <span aria-hidden="true" className="sm:hidden block w-9 h-1 mx-auto mt-2 rounded-full bg-press" />
        {head ? head({ close, titleId }) : (
          <div className="flex items-center gap-2 min-h-14 pl-5 pr-3">
            <h2 id={titleId} className="flex-1 min-w-0 text-lg font-semibold">{title}</h2>
            <button type="button" onClick={close} aria-label={t('error.close')} className="btn-icon bg-fill w-10"><X className="w-[1.125rem] h-[1.125rem]" strokeWidth={2.5} /></button>
          </div>
        )}
      </div>
      {saveFailed && <p role="alert" className="fade-in shrink-0 px-5 pb-3 text-sm font-medium text-bad">{t('error.not_saved')}</p>}
      {/* A form scrolls with its fields; a sheet without them, like the conversation, needs the focus itself */}
      <div {...(head ? {} : { role: 'group', 'aria-labelledby': titleId, tabIndex: 0 })} className="flex-1 min-h-0 overflow-y-auto -outline-offset-2 px-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        {typeof children === 'function' ? children(close) : children}
      </div>
      <Toast inSheet />{/* the one of the page is behind the sheet */}
    </dialog>
  )
}

const HIDE = 'flex-1 min-w-0 text-right bg-transparent focus:outline-none'

/* One field of a form as a row: the name on the left, the value on the right */
function Field({ field, value, set }) {
  const { t } = useTranslation()
  const id = useId()
  const { type = 'text', label, options, required, min, max, step, placeholder, unit, optional, say = String } = field
  const common = { id, required, value: value ?? '', onChange: (e) => set(e.target.value) }

  if (type === 'switch') {
    return (
      <label className="row justify-between cursor-pointer" htmlFor={id}>{label}
        <span className="relative shrink-0 w-[3.25rem] h-8">
          <input id={id} type="checkbox" role="switch" checked={Boolean(value)} onChange={(e) => set(e.target.checked)} className="peer absolute inset-0 w-full h-full opacity-0 cursor-pointer" />
          <span aria-hidden="true" className="absolute inset-0 rounded-full bg-press transition-colors duration-200 peer-checked:bg-topic-mark peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-topic pointer-events-none" />
          <span aria-hidden="true" className="absolute top-0.5 left-0.5 w-7 h-7 rounded-full bg-white shadow transition-transform duration-200 peer-checked:translate-x-5 pointer-events-none" />
        </span>
      </label>
    )
  }
  if (type === 'range') {
    const least = optional ? min - step : min // the first place of an optional slider means "not set", null
    const at = value ?? least
    const text = value === null ? t('ui.not_set') : say(value)
    return (
      <label className="block px-4 pt-2.5 pb-1.5">
        <span className="flex justify-between gap-3">{label}<span aria-hidden="true" className={`tabular-nums ${value === null ? 'text-dim' : 'font-semibold'}`}>{text}</span></span>
        <input {...common} type="range" aria-label={label} min={least} max={max} step={step} value={at} aria-valuetext={text}
          onChange={(e) => set(Number(e.target.value) < min ? null : Number(e.target.value))} style={{ '--part': `${((at - least) / (max - least)) * 100}%` }} />
      </label>
    )
  }
  if (type === 'long') {
    return (
      <div className="px-4 py-2.5 focus-within:bg-fill/50">
        <label htmlFor={id} className="block text-sm text-dim">{label}</label>
        <textarea {...common} rows={field.rows ?? 3} placeholder={placeholder} className="block w-full mt-0.5 resize-none focus:outline-none" />
      </div>
    )
  }
  if (type === 'title') { // the main text of the form: no name on the left, the hint is inside
    return <div className="px-4 py-1 focus-within:bg-fill/50"><input {...common} type="text" aria-label={label} placeholder={placeholder ?? label} autoComplete="off" className="block w-full min-h-11 text-lg font-medium focus:outline-none" /></div>
  }
  return (
    <div className="row focus-within:bg-fill/50">
      <label htmlFor={id} className="shrink-0">{label}</label>
      {options ? (
        <select {...common} className={`${HIDE} text-topic [text-align-last:right] cursor-pointer truncate`}>{options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select>
      ) : (
        <input {...common} type={type} min={min} max={max} step={step ?? (type === 'number' ? 'any' : undefined)} placeholder={placeholder}
          inputMode={type === 'number' ? 'decimal' : undefined} autoComplete={field.autoComplete ?? 'off'}
          className={`${HIDE} ${type === 'number' ? 'font-semibold tabular-nums' : ''} ${type === 'date' ? 'max-w-[10rem] ml-auto' : ''}`} />
      )}
      {unit && <span className="shrink-0 -ml-1.5 text-dim">{unit}</span>}
    </div>
  )
}

/* A sheet with a form. `fields`: groups of { name, label, type, ... }, each group is a card.
   `onSave` answers whether the record is saved. If not, the sheet stays open with everything that was typed.
   `ready`: whether there is something to save, when that is more than the required fields */
export function FormSheet({ title, topic, fields, start = {}, saveText, onSave, onClose, ready: enough, note, children }) {
  const { t } = useTranslation()
  const all = fields.flat().filter(Boolean)
  const [values, setValues] = useState(() => Object.fromEntries(all.map((f) => [f.name, start[f.name] ?? f.value ?? (f.options ? f.options[0][0] : f.optional ? null : '')])))
  const [busy, setBusy] = useState(false)
  const formId = useId()
  const ready = all.every((f) => !f.required || String(values[f.name] ?? '').trim()) && (enough?.(values) ?? true)

  const submit = async (e, close) => {
    e.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    const typed = Object.fromEntries(all.map((f) => [f.name, f.type === 'number' ? (values[f.name] === '' ? null : Number(values[f.name])) : typeof values[f.name] === 'string' && f.type !== 'password' ? values[f.name].trim() : values[f.name]]))
    if (await onSave(typed)) close()
    setBusy(false)
  }

  return (
    <Sheet topic={topic} onClose={onClose} head={({ close, titleId }) => (
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 min-h-14 px-2">
        <button type="button" onClick={close} className="btn-text justify-self-start font-normal">{t('settings.cancel')}</button>
        <h2 id={titleId} className="text-lg font-semibold text-center">{title}</h2>
        <button type="submit" form={formId} disabled={!ready} aria-busy={busy} className={`btn-text justify-self-end font-bold ${busy ? 'opacity-45' : ''}`}>{saveText ?? t('ui.save')}</button>
      </div>
    )}>
      {(close) => (
        <form id={formId} onSubmit={(e) => submit(e, close)} className="space-y-4 pt-1">
          {(Array.isArray(fields[0]) ? fields : [fields]).map((group, g) => (
            <div key={g} className="card rows overflow-hidden">
              {group.filter(Boolean).map((field) => <Field key={field.name} field={field} value={values[field.name]} set={(value) => setValues((v) => ({ ...v, [field.name]: value }))} />)}
            </div>
          ))}
          {note && <p className="px-4 text-sm text-dim">{note}</p>}
          {children?.(values, close)}
        </form>
      )}
    </Sheet>
  )
}
