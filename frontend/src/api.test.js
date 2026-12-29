/* node --test: the session logic of api.js against a stub of the server */
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { beforeEach, test } from 'node:test'

const saved = {}
globalThis.window = {
  localStorage: {
    getItem: (key) => saved[key] ?? null,
    setItem: (key, value) => { saved[key] = value },
    removeItem: (key) => { delete saved[key] },
  },
}
const { useStore } = await import('./store/index.js')
const { api, logout, sendChange } = await import('./api.js')
const { weekDates } = await import('./dates.js')
const { changes } = await import('./changes.js')

let calls, valid, cookie
const reply = (status, body) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
  calls = []
  valid = 'fresh'
  cookie = { user_id: 'me', token: 'fresh' }
  useStore.getState().setAuth({ user_id: 'me', token: 'expired', email: 'me@example.com', name: 'Me' })
  globalThis.fetch = async (url, { headers } = {}) => {
    calls.push(url)
    if (url === '/api/auth/refresh') return cookie ? reply(200, cookie) : reply(401, {})
    return headers?.Authorization === `Bearer ${valid}` ? reply(200, { ok: true }) : reply(401, {})
  }
})

test('the first visit takes the language of the browser, the next one the saved choice', async () => {
  const open = async (language) => {
    Object.defineProperty(globalThis, 'navigator', { value: { language }, configurable: true })
    return (await import(`./store/index.js?${Math.random()}`)).useStore
  }
  for (const [browser, language] of [['uk-UA', 'ua'], ['uk', 'ua'], ['en-GB', 'en'], ['de', 'en']]) {
    delete saved['knome-store']
    assert.equal((await open(browser)).getState().language, language)
  }
  ;(await open('uk')).getState().setLanguage('en')
  assert.equal((await open('uk')).getState().language, 'en')
})

test('both languages have every text, with the errors of the sign-in page', () => {
  const keys = (texts, path = '') =>
    Object.entries(texts).flatMap(([key, text]) => (typeof text === 'object' ? keys(text, `${path}${key}.`) : `${path}${key}`))
  const [en, ua] = ['en', 'ua'].map((language) =>
    JSON.parse(readFileSync(new URL(`./locales/${language}.json`, import.meta.url), 'utf8')))
  assert.deepEqual(keys(en).sort(), keys(ua).sort())
  for (const error of ['error', 'error_401', 'error_409', 'error_429', 'error_name', 'error_email', 'error_password']) {
    assert.match(en.login[error], /^[A-Z][a-z]/)
    assert.match(ua.login[error], /^[А-ЯІЇЄҐ]/)
  }
})

test('the meal plan starts on Monday in every time zone, with the month in the language of the interface', () => {
  for (const zone of ['America/New_York', 'Europe/Kyiv', 'Pacific/Auckland']) {
    process.env.TZ = zone
    const [en, ua] = ['en', 'ua'].map((language) => weekDates('2026-12-28', language))
    assert.deepEqual([en[0], en[6]], ['28 Dec', '3 Jan'], zone)
    assert.deepEqual([ua[0], ua[6]], ['28 груд.', '3 січ.'], zone)
  }
})

test('an expired token is replaced once for many calls', async () => {
  const answers = await Promise.all([api('/a'), api('/b'), api('/c')])
  assert.deepEqual(answers.map((r) => r.status), [200, 200, 200])
  assert.equal(calls.filter((url) => url === '/api/auth/refresh').length, 1)
})

test('after a reload the token comes from the cookie', async () => {
  useStore.setState({ token: null })
  assert.equal((await api('/a')).status, 200)
  assert.deepEqual(calls, ['/api/auth/refresh', '/api/a'])
})

test('the end of the session signs out and clears the chat', async () => {
  cookie = null
  useStore.getState().addMessage({ role: 'user', content: 'private' })
  assert.equal((await api('/a')).status, 401)
  assert.equal(useStore.getState().userId, null)
  assert.deepEqual(useStore.getState().messages, [])
})

test('a cookie of another account is not used', async () => {
  cookie = { user_id: 'somebody-else', token: 'fresh' }
  assert.equal((await api('/a')).status, 401)
  assert.equal(useStore.getState().userId, null)
})

test('a failing server does not sign out', async () => {
  globalThis.fetch = async (url) => reply(url === '/api/auth/refresh' ? 502 : 401, {})
  await assert.rejects(api('/a'))
  assert.equal(useStore.getState().userId, 'me')
})

test('a change that was not saved is an error for the page and for the person', async () => {
  const change = () => sendChange('POST', '/a', { mood: 8 }).then((saved) => [saved, useStore.getState().saveFailed])
  assert.deepEqual(await change(), [true, false])
  const { fetch } = globalThis
  for (const broken of [async () => reply(500, {}), async () => reply(422, {}), () => Promise.reject(new TypeError('Failed to fetch'))]) {
    globalThis.fetch = broken
    assert.deepEqual(await change(), [false, true])
  }
  globalThis.fetch = fetch
  assert.deepEqual(await change(), [true, false])
})

test('no page clears a form without looking whether it was saved', () => {
  const pages = new URL('./pages/', import.meta.url)
  const own = ['/monobank/setup/', '/monobank/sync/', '/finance/classify', '/report/weekly/'] // these show their own errors or save nothing
  let changes = 0
  for (const page of readdirSync(pages, { recursive: true }).filter((name) => name.endsWith(".jsx"))) {
    const code = readFileSync(new URL(page, pages), 'utf8')
    const calls = [...code.matchAll(/(.*)\bsendChange\('/g)]
    changes += calls.length
    for (const [, before] of calls) assert.match(before, /const ok = await $|if \(!?await $/, page)
    assert.equal(code.match(/const ok = /g)?.length, code.match(/if \(!?ok\)/g)?.length, page)
    for (const [, path] of code.matchAll(/\bapi\([`'](.+?)[`'], \{\s*method:/g)) assert.ok(own.some((p) => path.startsWith(p)), path)
  }
  assert.ok(changes > 40)
})

test('the token never reaches localStorage', async () => {
  await api('/a')
  assert.equal(useStore.getState().token, 'fresh')
  assert.ok(saved['knome-store'].includes('me@example.com'))
  assert.ok(!saved['knome-store'].includes('fresh'))
  await logout()
  assert.ok(!saved['knome-store'].includes('me@example.com'))
})

test('the panel names only the numbers that a message has changed', () => {
  const day = (month, sleep, active) => ({ money: { month }, health: { sleep, mood: null }, learning: { minutes: 0 }, workouts: 2, tasks: { active } })
  assert.deepEqual(changes(day(22109, null, 2), day(22359, 7, 2)), { money: 250, sleep: 7 })
  assert.deepEqual(changes(day(0.1, 7, 2), day(0.3, 7, 1)), { money: 0.2, tasks: -1 })
  assert.deepEqual(changes(day(5, 7, 1), day(5, 7, 1)), {})
})
