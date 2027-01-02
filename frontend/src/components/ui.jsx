/* The parts that every page is made of. Colours come from the nearest [data-topic], see index.css */
import { Children, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Check, ChevronRight, Plus, Trash2 } from 'lucide-react'
import { TOPICS } from '../topics'
import { remove } from '../records'

/* The white icon on a coloured square */
export function TopicIcon({ topic, small }) {
  const { Icon } = TOPICS[topic]
  return (
    <span data-topic={topic} aria-hidden="true"
      className={`shrink-0 flex items-center justify-center bg-topic-icon text-white ${small ? 'w-6 h-6 rounded-[7px]' : 'w-8 h-8 rounded-[9px]'}`}>
      <Icon className={small ? 'w-3.5 h-3.5' : 'w-[1.125rem] h-[1.125rem]'} strokeWidth={2.4} />
    </span>
  )
}

/* A page: a large title, its main button, and on a wide screen a second column.
   It has the same name as in the menus. `about`: the line that stands under this name on the page "More" */
export function Page({ topic, about, action, aside, narrow, children }) {
  const { t } = useTranslation()
  return (
    <div data-topic={topic} className="px-4 sm:px-6 lg:px-8 pt-3 lg:pt-8 pb-8 mx-auto max-w-6xl">
      <header className="flex items-start gap-3 mb-4 lg:mb-6">
        <div className="flex-1 min-w-0">
          <h1 className="text-3xl font-bold">{t(`nav.${topic}`)}</h1>
          {about && <p className="mt-0.5 text-dim">{t(`more.${topic}`)}</p>}
        </div>
        {action}
      </header>
      {aside ? (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_22rem] items-start">
          {/* On a phone the column with the sentences stands between the chart and the list */}
          <div className="contents xl:block xl:space-y-6">{children}</div>
          <div className="space-y-6 order-2 min-w-0">{aside}</div>
        </div>
      ) : <div className={`space-y-6 ${narrow ? 'lg:max-w-2xl' : ''}`}>{children}</div>}
    </div>
  )
}

export const AddButton = ({ children, ...props }) => (
  <button type="button" {...props} className="btn-solid pl-3"><Plus className="w-[1.125rem] h-[1.125rem]" strokeWidth={2.5} aria-hidden="true" />{children}</button>
)

/* A titled group. The title stands above the card, like in the settings of a phone.
   `quiet`: the page has already named the group, so until the wide screen the title is only for a screen reader */
export function Section({ title, action, note, quiet, className = '', children }) {
  return (
    <section className={`min-w-0 ${className}`}>
      {(title || action) && (
        <div className={`flex items-center gap-2 min-h-10 mb-1 pl-1 ${quiet ? 'max-xl:sr-only' : ''}`}>
          <h2 className="flex-1 min-w-0 text-xl font-bold">{title}</h2>
          {action}
        </div>
      )}
      {children}
      {note && <p className="mt-2 px-4 text-xs text-dim">{note}</p>}
    </section>
  )
}

/* Rows in one card. `rest`: how many rows stay behind the button */
export function Rows({ limit = Infinity, className = '', children }) {
  const { t } = useTranslation()
  const [all, setAll] = useState(false)
  const rows = Children.toArray(children)
  const cut = !all && rows.length > limit + 2
  if (!rows.length) return null
  return (
    <ul className={`card rows overflow-hidden ${className}`}>
      {cut ? rows.slice(0, limit) : rows}
      {cut && <li><button type="button" onClick={() => setAll(true)} className="row justify-center text-sm font-semibold text-topic">{t('ui.show_all', { count: rows.length })}</button></li>}
    </ul>
  )
}

/* It is hidden until it is needed, see .bin in index.css */
export function Bin({ id, name }) {
  const { t } = useTranslation()
  return (
    <button type="button" onClick={() => remove(id, name)} aria-label={t('action.delete', { name })} title={t('action.delete', { name })}
      className="bin btn-icon hover:text-bad"><Trash2 className="w-[1.125rem] h-[1.125rem]" /></button>
  )
}

/* One row. It is a link with `to`, a button that opens a sheet with `onClick`, and gets a bin with `record`: { id, name } */
export function Row({ topic, lead, title, sub, value, valueSub, to, onClick, record, end, label }) {
  const bin = record && <Bin {...record} />
  const inside = (
    <>
      {topic ? <TopicIcon topic={topic} /> : lead}
      <span className="flex-1 min-w-0">
        <span className="block break-words">{title}</span>
        {sub && <span className="block text-sm text-dim break-words">{sub}</span>}
      </span>
      {!onClick && bin}
      {(value || valueSub) && (
        <span className="shrink-0 text-right tabular-nums">
          {value && <span className="block font-semibold">{value}</span>}
          {valueSub && <span className="block text-sm text-dim">{valueSub}</span>}
        </span>
      )}
      {(to || (onClick && !end)) && <ChevronRight className="chevron w-4 h-4 -mr-1 shrink-0 text-dim opacity-60" aria-hidden="true" />}
    </>
  )
  if (to) return <li><Link to={to} className="row">{inside}</Link></li>
  if (onClick) return <li className="relative flex items-center"><button type="button" onClick={onClick} aria-label={label} aria-haspopup="dialog" className="row flex-1 min-w-0">{inside}</button>{end}{bin}</li>
  return <li className="flex items-center"><div className="row flex-1 min-w-0">{inside}</div>{end}</li>
}

/* On a touch screen the bins are hidden until the button "Delete" is pressed. In a `quiet` list it stands under the rows */
export function Editable({ title, action, note, quiet, className, children }) {
  const { t } = useTranslation()
  const [edit, setEdit] = useState(false)
  const bins = (place) => <button type="button" onClick={() => setEdit(!edit)} aria-pressed={edit} className={`bin-switch btn-text ${place}`}>{t(edit ? 'ui.ready' : 'ui.delete')}</button>
  return (
    <div data-edit={edit} className={className}>
      <Section quiet={quiet} title={title} note={note} action={<>{action}{bins(quiet ? 'max-xl:hidden' : '')}</>}>
        {children}
      </Section>
      {quiet && bins('flex mt-2 mx-auto xl:hidden')}
    </div>
  )
}

/* One choice of several: Day, Week, Month */
export function Segmented({ options, value, onChange, label, className = '' }) {
  return (
    <div role="group" aria-label={label} className={`${options.length > 3 ? 'flex' : 'grid grid-flow-col auto-cols-fr'} p-0.5 rounded-[11px] bg-fill ${className}`}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}
          className={`${options.length > 3 ? 'flex-auto px-1.5' : 'px-2.5'} min-w-0 rounded-[9px] text-sm transition duration-150 active:scale-[.98] ${
            key === value ? 'bg-[--thumb] font-semibold text-ink shadow-[0_1px_4px_rgb(0_0_0/.12)]' : 'text-dim hover:text-ink'}`}>
          {text}
        </button>
      ))}
    </div>
  )
}

/* The number moves to its new value instead of jumping */
export function useCount(value) {
  const [shown, setShown] = useState(value)
  const from = useRef(value)
  useEffect(() => {
    const start = from.current
    if (typeof value !== 'number' || typeof start !== 'number' || start === value || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      from.current = value
      setShown(value)
      return
    }
    const began = performance.now()
    let frame = requestAnimationFrame(function step(now) {
      const done = Math.min((now - began) / 900, 1)
      from.current = done < 1 ? start + (value - start) * (1 - (1 - done) ** 4) : value
      setShown(from.current)
      if (done < 1) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [value])
  return shown
}

/* A large number with a small grey unit. `parts` come from format.js. A sum too long for its card leaves the unit for the next line */
export function Figure({ parts, size = 'text-4xl', className = '' }) {
  return (
    <span className={`inline-flex flex-wrap items-baseline gap-x-1.5 font-bold tabular-nums ${size} ${className}`}>
      {parts.map(([value, unit]) => (
        <span key={unit} className="inline-flex flex-wrap items-baseline gap-x-[.15em]">{value}{unit && <span className="whitespace-nowrap text-[.5em] leading-none font-semibold text-dim tracking-normal">{unit}</span>}</span>
      ))}
    </span>
  )
}

/* The box is small, the button around it is big enough for a finger */
export function Tick({ label, done = false, disabled, onClick }) {
  return (
    <button type="button" role="checkbox" aria-checked={done} aria-label={label} disabled={disabled} onClick={onClick} className="group/tick w-10 h-10 -ml-2 -mr-2 shrink-0 flex items-center justify-center">
      <span className={`w-6 h-6 rounded-full border-2 flex items-center justify-center transition duration-150 group-active/tick:scale-90 ${
        done ? 'bg-topic-solid border-topic-solid' : 'border-dim/60 group-hover/tick:border-topic'}`}>
        <Check className={`w-3.5 h-3.5 transition-opacity duration-150 ${done ? 'text-white' : 'text-topic opacity-0 group-hover/tick:opacity-100'}`} strokeWidth={3.5} />
      </span>
    </button>
  )
}

/* A part of a whole: a limit, a level */
export function Bar({ part, over, label }) {
  return (
    <div role="img" aria-label={label} className="h-2 rounded-full bg-fill overflow-hidden">
      <div className={`h-full rounded-full transition-[width] duration-500 ${over ? 'bg-bad' : 'bg-topic-mark'}`} style={{ width: `${Math.min(Math.max(part, 0), 1) * 100}%` }} />
    </div>
  )
}

export function Empty({ topic, title, children }) {
  return (
    <div className="card flex flex-col items-center px-6 py-8 text-center">
      {topic && <TopicIcon topic={topic} />}
      <p className="mt-3 font-semibold">{title}</p>
      {children && <p className="mt-1 max-w-sm text-sm text-dim">{children}</p>}
    </div>
  )
}

export const Skeleton = ({ heights = [280, 120] }) => (
  <div aria-hidden="true" className="space-y-6">{heights.map((height, i) => <div key={i} className="skeleton" style={{ height }} />)}</div>
)

export function Failed({ onAgain }) {
  const { t } = useTranslation()
  return (
    <div className="card p-6 text-center">
      <p role="alert">{t('today.failed')}</p>
      <button type="button" onClick={onAgain} className="btn-soft mt-4">{t('today.again')}</button>
    </div>
  )
}
