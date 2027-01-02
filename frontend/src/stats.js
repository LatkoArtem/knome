/* Every number, chart and sentence of the interface is counted here, from the records that /api/records sends.
   No texts and no React: the components format what these functions return, and the tests call them directly. */
import { addDays, isoDay } from './dates.js'

export const DAYS = { day: 1, week: 7, month: 30 }
const WINDOW = 62 // days that the server sends, see backend/api/records.py
export const ENOUGH_SLEEP = 7 * 60

const row = (at, value, record) => ({ ...record, at, day: at.slice(0, 10), value })
const of = (data, type) => data.records[type] ?? []

/* `topic`: whose colour and page. `how` the records become one number: a sum; a mean of the days that have a record ("mean");
   the same with one value a day, the last that was written, because a night has one length ("last");
   a mean of the sums of the days, where today is not over yet ("daily"). Time is always in minutes. */
export const METRICS = {
  spent: { topic: 'money', how: 'sum', rows: (d) => of(d, 'Transaction').filter((r) => r.currency === d.currency).map((r) => row(r.date, r.amount, r)) },
  sleep: { topic: 'sleep', how: 'last', max: 600, rows: (d) => of(d, 'CheckIn').filter((r) => r.sleep_hours != null).map((r) => row(r.date, r.sleep_hours * 60, r)) },
  mood: { topic: 'health', how: 'mean', min: 1, max: 10, rows: (d) => of(d, 'CheckIn').filter((r) => r.mood != null).map((r) => row(r.date, r.mood, r)) },
  energy: { topic: 'health', how: 'mean', min: 1, max: 10, rows: (d) => of(d, 'CheckIn').filter((r) => r.energy != null).map((r) => row(r.date, r.energy, r)) },
  calories: { topic: 'health', how: 'daily', rows: (d) => of(d, 'FoodEntry').map((r) => row(r.date, r.calories ?? null, r)) },
  study: { topic: 'learning', how: 'sum', rows: (d) => of(d, 'LearningSession').map((r) => row(r.date, r.duration ?? 0, r)) },
  workout: { topic: 'workout', how: 'sum', rows: (d) => of(d, 'WorkoutSession').map((r) => row(r.date, r.duration ?? 0, r)) },
  done: { topic: 'tasks', how: 'sum', rows: (d) => of(d, 'Task').filter((r) => r.status === 'done' && r.done_at).map((r) => row(r.done_at, 1, r)) },
  focus: { topic: 'tasks', how: 'sum', rows: (d) => of(d, 'PomodoroSession').filter((r) => r.completed).map((r) => row(r.date, r.duration ?? 0, r)) },
}

/* Expenses in other currencies are never added up with the main one: they are only in the list */
export const inOtherCurrencies = (data) => of(data, 'Transaction').filter((r) => r.currency !== data.currency).map((r) => row(r.date, r.amount, r))

/* The newest first. A record about a past day has no time: it was written after that day, so it is the last one there */
const time = ({ at }) => (at.length > 10 ? at : `${at}T24`)
export const newest = (rows) => rows.sort((a, b) => (time(a) < time(b) ? 1 : -1))
export const rowsOf = (data, metric) => newest(METRICS[metric].rows(data))

const sum = (values) => values.reduce((a, b) => a + b, 0)
const mean = (values) => (values.length ? sum(values) / values.length : null)

/* { day: value }. A value that is not known does not count */
function daily(rows, how) {
  const found = {}
  for (const r of rows) if (r.value !== null) (found[r.day] ??= []).push(r.value)
  const one = { mean, last: ([latest]) => latest }[how] ?? sum
  return Object.fromEntries(Object.entries(found).map(([day, values]) => [day, one(values)]))
}

/* One point a day. A day without records is 0 in a sum and a gap in a mean */
export function byDay(rows, how, last, days) {
  const found = daily(rows, how)
  return Array.from({ length: days }, (_, i) => {
    const day = addDays(last, i - days + 1)
    return { day, value: found[day] ?? (how === 'sum' ? 0 : null) }
  })
}

const byHour = (rows, day) => Array.from({ length: 24 }, (_, hour) => ({
  day, hour, value: sum(rows.filter((r) => r.day === day && Number(r.at.slice(11, 13)) === hour).map((r) => r.value)),
}))

const inOne = (points, how) => (how === 'sum' ? sum(points.map((p) => p.value)) : mean(points.map((p) => p.value).filter((v) => v !== null)))

/* A day, 7 or 30 days, `back` such periods ago, next to the period before it.
   `before` is null when the records do not cover that period: then there is nothing to compare with. */
export function period(data, metric, unit, back = 0, today = isoDay()) {
  const { how } = METRICS[metric]
  const rows = rowsOf(data, metric)
  const days = DAYS[unit]
  const last = addDays(today, -back * days)
  const first = addDays(last, 1 - days)
  let points = unit === 'day' ? byHour(rows, last) : byDay(rows, how, last, days)
  // Half a day of food is not a day: today is drawn pale and stays out of the mean
  const over = how === 'daily' ? points.filter((p) => p.day !== today && p.value !== null) : []
  if (over.length) points = points.map((p) => (p.day === today && p.value !== null ? { ...p, pale: true } : p))
  const earlier = byDay(rows, how, addDays(first, -1), days)
  const covered = how === 'sum'
    ? rows.some((r) => r.day <= earlier[0].day)
    : earlier.filter((p) => p.value !== null).length >= Math.min(days, 3)
  return {
    first, last, points,
    rows: rows.filter((r) => r.day >= first && r.day <= last),
    value: inOne(unit === 'day' ? byDay(rows, how, last, 1) : over.length ? over : points, how),
    before: covered && earlier[0].day > addDays(today, -WINDOW) && (how !== 'daily' || over.length) ? inOne(earlier, how) : null,
    hasEarlier: rows.some((r) => r.day < first),
  }
}

/* [{ name, value }] with the largest first */
export function groups(rows, key) {
  const found = {}
  for (const r of rows) found[r[key]] = (found[r[key]] ?? 0) + r.value
  return Object.entries(found).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value)
}

/* How much higher the mood is after 7 hours of sleep and more. Null when there is too little to compare */
export function moodAfterSleep(data) {
  const [slept, moods] = ['sleep', 'mood'].map((metric) => daily(rowsOf(data, metric), METRICS[metric].how))
  const [long, short] = [true, false].map((enough) => Object.keys(slept).filter((day) => day in moods && (slept[day] >= ENOUGH_SLEEP) === enough).map((day) => moods[day]))
  if (long.length < 5 || short.length < 5) return null
  const by = Math.round((mean(long) - mean(short)) * 10) / 10
  return by >= 0.5 ? by : null
}

const LEAST = { spent: 10, sleep: 5, mood: 0.2, energy: 0.2, calories: 20, study: 5, workout: 5, done: 1, focus: 5 } // a smaller difference is "the same"

/* Sentences about a period: { key, ...numbers }. The keys are in the texts under `highlight` */
export function highlights(data, metric, unit, back = 0, today = isoDay()) {
  const { value, before, points, rows } = period(data, metric, unit, back, today)
  const said = []
  const say = (key, numbers = {}) => said.push({ key, topic: METRICS[metric].topic, ...numbers })
  if (!rows.length) return said
  const days = points.filter((p) => p.value)

  if (before !== null && unit !== 'day' && (before || metric !== 'spent')) {
    const by = value - before
    if (Math.abs(by) < LEAST[metric]) say(`${metric}_same`, { unit })
    else say(`${metric}_${by > 0 ? 'more' : 'less'}`, { unit, by: Math.abs(by), part: Math.round((Math.abs(by) / (before || 1)) * 100) })
  }
  if (metric === 'spent') {
    const [top] = groups(rows, 'category')
    if (value > top.value) say('spent_top', { category: top.name, by: top.value, part: Math.round((top.value / value) * 100) })
    const largest = rows.reduce((a, b) => (b.value > a.value ? b : a))
    if (rows.length > 2 && unit !== 'day') say('spent_largest', { name: largest.description, category: largest.category, day: largest.day, by: largest.value })
  }
  if (metric === 'sleep') {
    say('sleep_enough', { n: days.filter((p) => p.value >= ENOUGH_SLEEP).length, of: days.length })
    if (days.length > 2) {
      const shortest = days.reduce((a, b) => (b.value < a.value ? b : a))
      say('sleep_shortest', { day: shortest.day, by: shortest.value })
    }
  }
  if (metric === 'mood' && days.length > 2) {
    const best = days.reduce((a, b) => (b.value >= a.value ? b : a))
    say('mood_best', { day: best.day, by: best.value })
  }
  if (metric === 'sleep' || metric === 'mood') {
    const by = moodAfterSleep(data)
    if (by) say('mood_after_sleep', { by })
  }
  if (metric === 'study') {
    const topics = groups(rows.filter((r) => r.topic_id), 'topic_id')
    if (topics.length > 1) say('study_top', { name: topics[0].name, by: topics[0].value })
    if (days.length > 1) say('study_days', { n: days.length, of: points.length })
  }
  if (metric === 'workout') say('workout_count', { n: rows.length, by: value / rows.length })
  if (['done', 'focus', 'calories'].includes(metric) && days.length > 2) {
    const top = days.reduce((a, b) => (b.value >= a.value ? b : a))
    say(`${metric}_top`, { day: top.day, by: top.value })
  }
  return said
}

/* The bars of the next 30 days. `light` is the everyday part, the payment of a month stands on it, so the bars add up to the total */
export const forecastPoints = (days) => days.map(({ date, amount, regular }) => ({ day: date, value: amount + regular, light: amount }))

/* The six cards of the main screen: the last 7 days, the number of the topic and what was added today */
export function cards(data, today = isoDay()) {
  const card = (metric, days = 7) => {
    const rows = rowsOf(data, metric)
    const { how } = METRICS[metric]
    const total = byDay(rows, how, today, days)
    return { points: byDay(rows, how, today, 7), value: inOne(total, how), today: total.at(-1).value, latest: rows[0] }
  }
  const last = (metric) => {
    const { latest, value, ...rest } = card(metric)
    return { ...rest, value: latest?.day >= addDays(today, -6) ? latest.value : null, average: value, day: latest?.day }
  }
  const workout = card('workout')
  const done = card('done')
  return {
    money: card('spent', 30),
    sleep: last('sleep'),
    health: last('mood'),
    learning: card('study'),
    workout: { ...workout, value: rowsOf(data, 'workout').filter((r) => r.day > addDays(today, -7)).length, minutes: workout.value },
    tasks: { ...done, value: data.tasks.length, done: done.value },
  }
}

/* { money: 250 }: how much the number of every card has changed. A night without a record is null: its first value is a change too */
export const changes = (before, after) => Object.fromEntries(
  Object.keys(after)
    .map((topic) => [topic, Math.round(((after[topic].value ?? 0) - (before[topic].value ?? 0)) * 100) / 100])
    .filter(([, by]) => by)
)

/* Two to four sentences for the main screen, the ones that ask for an action first */
export function dayHighlights(data, today = isoDay()) {
  const said = []
  if (data.due.length) said.push({ key: 'due', topic: 'learning', name: data.due.slice(0, 3).join(', ') })
  const next = data.tasks.filter((task) => task.due_date).sort((a, b) => (a.due_date < b.due_date ? -1 : 1))[0]
  if (next && next.due_date <= addDays(today, 3)) said.push({ key: next.due_date < today ? 'task_late' : 'task_soon', topic: 'tasks', name: next.title, day: next.due_date })

  const night = cards(data, today).sleep
  const usual = period(data, 'sleep', 'month', 0, today).value
  if (night.day === today && Math.abs(night.value - usual) >= 20) {
    said.push({ key: night.value < usual ? 'night_short' : 'night_long', topic: 'sleep', by: Math.abs(night.value - usual) })
  }
  const spent = highlights(data, 'spent', 'week', 0, today).find(({ key }) => /_(more|less)$/.test(key))
  if (spent) said.push(spent)
  const mood = moodAfterSleep(data)
  if (mood) said.push({ key: 'mood_after_sleep', topic: 'health', by: mood })
  return said.slice(0, 4)
}

/* Everything that was written on a day, the newest first: { id, topic, at, type, record } */
const FEED = { Transaction: 'money', CheckIn: 'health', FoodEntry: 'health', LearningSession: 'learning', WorkoutSession: 'workout', PomodoroSession: 'tasks', JournalEntry: 'journal', GratitudeEntry: 'journal', Interaction: 'contacts' }
export function feed(data, day = isoDay()) {
  const rows = Object.entries(FEED).flatMap(([type, topic]) => of(data, type).map((record) => ({ id: record.id, topic, type, at: record.date, record })))
  const tasks = of(data, 'Task').map((record) => ({ id: record.id, topic: 'tasks', type: 'Task', at: record.done_at || record.created_at, record }))
  return newest([...rows, ...tasks].filter(({ at }) => at?.slice(0, 10) === day))
}
