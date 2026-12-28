/* YYYY-MM-DD in local time. toISOString() gives UTC, which is still yesterday after midnight in Kyiv. */
export const isoDay = (date = new Date()) => date.toLocaleDateString('sv-SE')

/* The seven days from a Monday as "21 Dec". A date without a time is read as UTC, which is Sunday evening in New York. */
export const weekDates = (monday, language) => Array.from({ length: 7 }, (_, i) => {
  const day = new Date(`${monday}T00:00`)
  day.setDate(day.getDate() + i)
  return day.toLocaleDateString(language === 'ua' ? 'uk-UA' : 'en-GB', { day: 'numeric', month: 'short' })
})
