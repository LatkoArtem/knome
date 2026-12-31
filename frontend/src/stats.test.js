/* node --test: what the cards, the charts and the sentences are counted from */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { addDays } from './dates.js'
import { byDay, cards, changes, dayHighlights, feed, groups, highlights, moodAfterSleep, period } from './stats.js'

const TODAY = '2026-12-31'
const ago = (days, hour = '12') => `${addDays(TODAY, -days)}T${hour}:00:00+02:00`
const spent = (days, amount, category = 'їжа', currency = 'UAH', hour) => ({ id: `t${days}${amount}`, date: ago(days, hour), amount, category, currency, description: '' })
const night = (days, sleep_hours, mood = null) => ({ id: `c${days}`, date: ago(days, '07'), sleep_hours, mood, energy: null })
const data = (records = {}, rest = {}) => ({ currency: 'UAH', records, tasks: [], due: [], ...rest })

test('a day without records is 0 in a sum and a gap in a mean', () => {
  const rows = [{ day: TODAY, value: 6 }, { day: TODAY, value: 8 }]
  assert.deepEqual(byDay(rows, 'sum', TODAY, 2).map((p) => p.value), [0, 14])
  assert.deepEqual(byDay(rows, 'mean', TODAY, 2).map((p) => p.value), [null, 7])
})

test('a period is compared only with a period that has records', () => {
  const all = data({ Transaction: [spent(0, 100), spent(6, 50), spent(7, 30), spent(13, 10), spent(20, 5), spent(0, 40, 'їжа', 'USD')] })
  const week = period(all, 'spent', 'week', 0, TODAY)
  assert.deepEqual([week.first, week.last, week.points.length, week.value, week.before], ['2026-12-25', TODAY, 7, 150, 40])
  assert.equal(period(all, 'spent', 'week', 1, TODAY).value, 40)
  assert.equal(period(data({ Transaction: [spent(0, 100), spent(8, 30)] }), 'spent', 'week', 0, TODAY).before, null) // it began in the middle of that week
  assert.equal(period(all, 'spent', 'month', 1, TODAY).before, null) // the server does not send so much
  const day = period(data({ Transaction: [spent(0, 100, 'їжа', 'UAH', '09'), spent(0, 20, 'їжа', 'UAH', '18')] }), 'spent', 'day', 0, TODAY)
  assert.deepEqual([day.points.length, day.points[9].value, day.points[18].value, day.value], [24, 100, 20, 120])
})

test('nights are averaged, not added up', () => {
  const week = period(data({ CheckIn: [night(0, 6), night(1, 8), night(8, 7), night(9, 7), night(10, 7)] }), 'sleep', 'week', 0, TODAY)
  assert.deepEqual([week.value, week.before], [420, 420])
  assert.equal(period(data({ CheckIn: [night(0, 6)] }), 'sleep', 'week', 0, TODAY).before, null)
})

test('a sentence says what the numbers say', () => {
  const all = data({ Transaction: [spent(0, 300), spent(2, 100, 'транспорт'), spent(3, 100), spent(8, 1000), spent(20, 5)] })
  assert.deepEqual(highlights(all, 'spent', 'week', 0, TODAY).map(({ key, by, part }) => [key, by, part]), [
    ['spent_less', 500, 50], ['spent_top', 400, 80], ['spent_largest', 300, undefined],
  ])
  const nights = data({ CheckIn: [night(0, 5), night(1, 7), night(2, 8)] })
  assert.deepEqual(highlights(nights, 'sleep', 'week', 0, TODAY).map(({ key, by, n, of }) => [key, by ?? n, of]), [['sleep_enough', 2, 3], ['sleep_shortest', 300, undefined]])
  assert.deepEqual(highlights(data(), 'spent', 'week', 0, TODAY), [])
})

test('the mood after a long night needs five nights of both kinds', () => {
  const nights = (n) => [...Array(n)].flatMap((_, i) => [night(i, 8, 8), night(i + 20, 5, 6)])
  assert.equal(moodAfterSleep(data({ CheckIn: nights(5) })), 2)
  assert.equal(moodAfterSleep(data({ CheckIn: nights(4) })), null)
})

test('a message changes the card it is about and nothing else', () => {
  const before = data({ Transaction: [spent(3, 100)] })
  const after = data({ Transaction: [spent(3, 100), spent(0, 250)] })
  assert.deepEqual(changes(cards(before, TODAY), cards(after, TODAY)), { money: 250 })
  assert.equal(cards(after, TODAY).money.today, 250)
  const slept = data({ ...after.records, CheckIn: [night(0, 7, 8)] }, { tasks: [{ id: 'a', title: 'a' }] })
  assert.deepEqual(changes(cards(after, TODAY), cards(slept, TODAY)), { sleep: 420, health: 8, tasks: 1 })
  assert.deepEqual(changes(cards(slept, TODAY), cards(slept, TODAY)), {})
})

test('the main screen begins with what has to be done', () => {
  const all = data({ CheckIn: [night(0, 5), night(1, 8), night(2, 8), night(3, 8)] }, {
    due: ['SQL'], tasks: [{ id: 'a', title: 'later', due_date: addDays(TODAY, 9) }, { id: 'b', title: 'slides', due_date: addDays(TODAY, 2) }, { id: 'c', title: 'free', due_date: '' }],
  })
  assert.deepEqual(dayHighlights(all, TODAY).map(({ key, name }) => [key, name]), [['due', 'SQL'], ['task_soon', 'slides'], ['night_short', undefined]])
})

test('the feed of a day has every kind of record, the newest first', () => {
  const all = data({
    Transaction: [spent(0, 250, 'їжа', 'UAH', '18'), spent(1, 90)], CheckIn: [night(0, 7)],
    Task: [{ id: 'a', title: 'a', created_at: ago(5), done_at: ago(0, '10'), status: 'done' }, { id: 'b', title: 'b', created_at: ago(1), status: 'active' }],
  })
  assert.deepEqual(feed(all, TODAY).map(({ type }) => type), ['Transaction', 'Task', 'CheckIn'])
})

test('categories stand from the largest', () => {
  assert.deepEqual(groups([{ c: 'a', value: 1 }, { c: 'b', value: 5 }, { c: 'a', value: 2 }], 'c'), [{ name: 'b', value: 5 }, { name: 'a', value: 3 }])
})
