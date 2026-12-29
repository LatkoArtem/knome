import i18n from './i18n'

const locale = () => (i18n.language === 'ua' ? 'uk-UA' : 'en-GB')

/* 21904.5 -> "21 905" in Ukrainian, "21,905" in English */
export const number = (value) => Number(value ?? 0).toLocaleString(locale(), { maximumFractionDigits: 0 })

/* "2026-12-29" -> "29 Dec", a far date with its year: "17 Jul 2027". The time is there so that the date is not read as UTC */
export const shortDate = (iso, options) => {
  if (!iso) return ''
  const day = new Date(`${iso.slice(0, 10)}T00:00`)
  const year = Math.abs(day - Date.now()) < 150 * 864e5 ? undefined : 'numeric'
  return day.toLocaleDateString(locale(), options ?? { day: 'numeric', month: 'short', year })
}
