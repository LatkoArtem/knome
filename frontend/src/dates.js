/* YYYY-MM-DD in local time. toISOString() gives UTC, which is still yesterday after midnight in Kyiv. */
export const isoDay = (date = new Date()) => date.toLocaleDateString('sv-SE')

/* "2026-12-29" as a date. A date without a time is read as UTC, which is the evening before in New York. */
export const localDate = (day) => new Date(`${day}T00:00`)

export const addDays = (day, n) => {
  const date = localDate(day)
  date.setDate(date.getDate() + n)
  return isoDay(date)
}

/* The Monday of the week of a day */
export const monday = (day) => addDays(day, -((localDate(day).getDay() + 6) % 7))

/* The seven days from a Monday as "21 Dec" */
export const weekDates = (first, language) => Array.from({ length: 7 }, (_, i) =>
  localDate(addDays(first, i)).toLocaleDateString(language === 'ua' ? 'uk-UA' : 'en-GB', { day: 'numeric', month: 'short' }))
