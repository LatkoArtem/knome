import i18n, { catName } from './i18n.js'
import { addDays, isoDay, localDate } from './dates.js'

const locale = () => (i18n.language === 'uk' ? 'uk-UA' : 'en-GB')

/* 21904.5 -> "21 905" in Ukrainian, "21,905" in English */
export const number = (value, digits = 0) => Number(value ?? 0).toLocaleString(locale(), { maximumFractionDigits: digits })

/* Money in a large figure and in a sentence: from a million it is short, "1.23m" or "1,23 млн", and fits a card of a phone */
export const money = (value) => (Math.abs(value) < 1e6 ? number(value)
  : Number(value).toLocaleString(locale(), { notation: 'compact', maximumFractionDigits: 2 }))

/* "2026-12-29" -> "29 Dec", a far date with its year: "17 Jul 2027" */
const withYear = (day, month) => ({ day: 'numeric', month, year: Math.abs(localDate(day) - Date.now()) < 150 * 864e5 ? undefined : 'numeric' })
export const shortDate = (iso, options) => {
  if (!iso) return ''
  const day = iso.slice(0, 10)
  return localDate(day).toLocaleDateString(locale(), options ?? withYear(day, 'short'))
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
export const inDays = (n) => (n > 1 ? i18n.t('time.in_days', { days: i18n.t('time.days', { count: n }) }) : i18n.t(n ? 'time.tomorrow' : 'time.today'))

export const span = (first, last) => (first === last ? dayName(first) : `${shortDate(first, { day: 'numeric', month: 'short' })} – ${shortDate(last, { day: 'numeric', month: 'short' })}`)

/* A value as [number, unit] pairs, because the unit is smaller: [["7", "h"], ["12", "min"]] */
export function parts(metric, value, currency) {
  if (value === null || value === undefined) return [['–', '']]
  if (metric === 'spent') return [[money(value), currency]]
  if (metric === 'calories') return [[number(value), i18n.t('unit.kcal')]]
  if (metric === 'mood' || metric === 'energy') return [[number(value, 1), i18n.t('unit.of_ten')]]
  if (metric === 'done') return [[number(value), i18n.t('unit.done')]]
  const minutes = Math.round(value)
  const hours = Math.floor(minutes / 60)
  return [hours && [number(hours), i18n.t('unit.h')], (minutes % 60 || !hours) && [String(minutes % 60), i18n.t('unit.min')]].filter(Boolean)
}

// The spaces do not break, so a number never leaves its unit on the line above
export const words = (metric, value, currency) => parts(metric, value, currency).flat().join('\u00a0').trim()

/* The same in an answer of the server, which comes as plain text */
export const unbroken = (text) => text.replace(/(\d) (?=(год|хв|ккал|h|min|kcal|UAH|USD|EUR)(?!\p{L}))/gu, '$1\u00a0').replace(/(\d\u00a0(?:год|h)) (?=\d+\u00a0(?:хв|min)(?!\p{L}))/gu, '$1\u00a0')

/* A sentence of stats.js in the language of the interface. A name or a date may end with its own dot: the sentence needs only one */
export function sentence({ key, by, day, unit, category, name, ...rest }, currency) {
  const metric = key.startsWith('night') ? 'sleep' : key === 'mood_after_sleep' ? 'mood' : key.split('_')[0]
  return i18n.t(`highlight.${key}`, {
    ...rest,
    by: by === undefined ? '' : metric === 'done' ? number(by)
      : metric !== 'mood' && metric !== 'energy' ? words(metric, by, currency)
        : key === 'mood_best' ? number(by, 1) : i18n.t('unit.point', { n: number(by, 1), count: Math.round(by * 10) / 10 }),
    day: day && (Math.abs(Date.now() - localDate(day)) < 6 * 864e5 ? weekday(day) : shortDate(day, withYear(day, 'long'))),
    before: unit && i18n.t(`time.before_${unit}`),
    category: category && catName(i18n.t, category),
    name: name || (category && catName(i18n.t, category)),
  }).replace(/(?<!\.)\.\.$/, '.')
}
