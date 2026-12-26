/* YYYY-MM-DD in local time. toISOString() gives UTC, which is still yesterday after midnight in Kyiv. */
export const isoDay = (date = new Date()) => date.toLocaleDateString('sv-SE')
