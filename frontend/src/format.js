import i18n from './i18n'
import { addDays, isoDay, localDate } from './dates'

const locale = () => (i18n.language === 'ua' ? 'uk-UA' : 'en-GB')

/* 21904.5 -> "21 905" in Ukrainian, "21,905" in English */
export const number = (value, digits = 0) => Number(value ?? 0).toLocaleString(locale(), { maximumFractionDigits: digits })

/* "2026-12-29" -> "29 Dec", a far date with its year: "17 Jul 2027" */
export const shortDate = (iso, options) => {
  if (!iso) return ''
  const day = localDate(iso.slice(0, 10))
  const year = Math.abs(day - Date.now()) < 150 * 864e5 ? undefined : 'numeric'
  return day.toLocaleDateString(locale(), options ?? { day: 'numeric', month: 'short', year })
}

/* "Today", "Yesterday", "Mon, 29 Dec" */
export const dayName = (day) => {
  if (day === isoDay()) return i18n.t('time.today')
  if (day === addDays(isoDay(), -1)) return i18n.t('time.yesterday')
  if (day === addDays(isoDay(), 1)) return i18n.t('time.tomorrow')
  return shortDate(day, { weekday: 'short', day: 'numeric', month: 'short' })
}

export const weekday = (day, weekdayStyle = 'long') => shortDate(day, { weekday: weekdayStyle })
export const clock = (iso) => (iso?.length > 10 ? new Date(iso).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' }) : '')
export const inDays = (n) => (n > 1 ? i18n.t('time.in_days', { n }) : i18n.t(n ? 'time.tomorrow' : 'time.today'))

export const span = (first, last) => (first === last ? dayName(first) : `${shortDate(first, { day: 'numeric', month: 'short' })} – ${shortDate(last, { day: 'numeric', month: 'short' })}`)

/* A value as [number, unit] pairs, because the unit is smaller: [["7", "h"], ["12", "min"]] */
export function parts(metric, value, currency) {
  if (value === null || value === undefined) return [['–', '']]
  if (metric === 'spent') return [[number(value), currency]]
  if (metric === 'calories') return [[number(value), i18n.t('unit.kcal')]]
  if (metric === 'mood' || metric === 'energy') return [[number(value, 1), i18n.t('unit.of_ten')]]
  if (metric === 'done') return [[number(value), i18n.t('unit.done')]]
  const minutes = Math.round(value)
  const hours = Math.floor(minutes / 60)
  return [hours && [number(hours), i18n.t('unit.h')], (minutes % 60 || !hours) && [String(minutes % 60), i18n.t('unit.min')]].filter(Boolean)
}

// The spaces do not break, so a number never leaves its unit on the line above
export const words = (metric, value, currency) => parts(metric, value, currency).flat().join('\u00a0').trim()
