/* node --test: numbers, dates and sentences as the person reads them, in both languages */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} }
const { default: i18n } = await import('./i18n.js')
const { addDays, isoDay } = await import('./dates.js')
const { inDays, money, sentence, unbroken, words } = await import('./format.js')

const TEXTS = Object.fromEntries([['uk', 'ua'], ['en', 'en']].map(([code, file]) => [code, JSON.parse(readFileSync(new URL(`./locales/${file}.json`, import.meta.url), 'utf8'))]))
const inBoth = async (check) => { for (const code of ['uk', 'en']) { await i18n.changeLanguage(code); check(code) } }

test('a word agrees with its number', async () => {
  const workouts = (count) => i18n.t('cards.unit_workout', { count })
  await i18n.changeLanguage('uk')
  assert.deepEqual([1, 2, 5, 21, 0].map(workouts), ['заняття', 'заняття', 'занять', 'заняття', 'занять'])
  assert.deepEqual([1, 3, 9, 21].map(inDays), ['Завтра', 'через 3 дні', 'через 9 днів', 'через 21 день'])
  assert.match(sentence({ key: 'mood_more', by: 1, unit: 'week' }), /на 1 бал,/)
  assert.match(sentence({ key: 'mood_after_sleep', by: 0.5 }), /на 0,5 бала\.$/)
  await i18n.changeLanguage('en')
  assert.deepEqual([1, 2].map(workouts), ['session', 'sessions'])
  assert.deepEqual([1, 9].map(inDays), ['Tomorrow', 'in 9 days'])
})

test('a text with forms has every form of its language', () => {
  for (const [code, texts] of Object.entries(TEXTS)) {
    const forms = new Intl.PluralRules(code).resolvedOptions().pluralCategories
    for (const group of Object.values(texts)) {
      for (const key of Object.keys(group).filter((name) => name.endsWith('_one'))) {
        for (const form of forms) assert.ok(group[key.replace(/one$/, form)], `${code}: ${key} ${form}`)
      }
    }
  }
})

test('a sentence ends with one dot', async () => {
  const day = addDays(isoDay(), -20)
  await inBoth((code) => {
    for (const key of Object.keys(TEXTS[code].highlight)) {
      for (const when of [day, addDays(isoDay(), -400), isoDay()]) {
        const said = sentence({ key, by: 250, day: when, unit: 'week', category: 'їжа', name: 'Купити хліб.', part: 5, n: 2, of: 7 }, 'UAH')
        assert.match(said, /[^.]\.$/, `${code}: ${said}`)
        assert.doesNotMatch(said, /\{\{|undefined|NaN/, said)
      }
    }
  })
})

test('a number of an answer stays on one line with its unit', () => {
  assert.equal(unbroken('Сон: 6 год 30 хв, 250 UAH, 3 хвилини, 2 hours'), 'Сон: 6\u00a0год\u00a030\u00a0хв, 250\u00a0UAH, 3 хвилини, 2 hours')
  assert.equal(unbroken('Study: 2 h 25 min in 3 sessions. 7 h 2 days'), 'Study: 2\u00a0h\u00a025\u00a0min in 3 sessions. 7\u00a0h 2 days')
})

test('a very large sum is short, so a card of a phone holds it', async () => {
  await i18n.changeLanguage('uk')
  assert.deepEqual([14480, 999999, 1230000, 99999999999].map((value) => money(value).replace(/\s/g, ' ')), ['14 480', '999 999', '1,23 млн', '100 млрд'])
  await i18n.changeLanguage('en')
  assert.equal(words('spent', 1230000, 'UAH'), '1.23m\u00a0UAH')
})
