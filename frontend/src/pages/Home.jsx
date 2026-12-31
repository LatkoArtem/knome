import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isoDay, monday, weekDates } from '../dates'
import { dayName } from '../format'
import { change, useAnswer } from '../records'
import PanelPage, { Later, listOf } from '../components/Panels'
import { FormSheet } from '../components/Sheet'
import { Failed, Row, Rows, Skeleton, Tick } from '../components/ui'

const CHORES = ['cleaning', 'maintenance', 'garden', 'appliances', 'other']
const FREQUENCY = ['weekly', 'daily', 'biweekly', 'monthly', 'quarterly', 'yearly']
const GOODS = ['produce', 'dairy', 'meat', 'bakery', 'household', 'hygiene', 'other']
const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

/* The dishes of this week. The button appears after a change */
function Meals() {
  const { t, i18n } = useTranslation()
  const week = monday(isoDay())
  const answer = useAnswer(`/household/meal-plan/{u}?week_start=${week}`)
  const [typed, setTyped] = useState({})
  const [saved, setSaved] = useState(false)
  useEffect(() => { if (saved) { const timer = setTimeout(setSaved, 2500, false); return () => clearTimeout(timer) } }, [saved])
  if (!answer) return answer === null ? <Skeleton heights={[400]} /> : <Failed onAgain={() => window.location.reload()} />

  const value = (key) => typed[key] ?? answer[key] ?? ''
  const field = (key) => ({ value: value(key), onChange: (e) => setTyped((v) => ({ ...v, [key]: e.target.value })) })
  const save = async (e) => {
    e.preventDefault()
    const plan = Object.fromEntries([...DAYS, 'prep_notes'].map((key) => [key, value(key)]))
    if (!await change('PUT', '/household/meal-plan/{u}', { week_start: week, ...plan })) return
    setTyped({})
    setSaved(true)
  }
  return (
    <form onSubmit={save}>
      <div className="card rows overflow-hidden">
        {DAYS.map((day, i) => (
          <label key={day} className="row focus-within:bg-fill/50">
            <span className="w-24 shrink-0"><span className="block text-sm font-semibold">{t(`home.day_${day}`)}</span><span className="block text-xs text-dim">{weekDates(week, i18n.language)[i]}</span></span>
            <input {...field(day)} type="text" placeholder={t('home.meals_placeholder')} className="flex-1 min-w-0 focus:outline-none" />
          </label>
        ))}
        <label className="block px-4 py-2.5 focus-within:bg-fill/50">
          <span className="block text-sm font-semibold">{t('home.prep_notes')}</span>
          <textarea {...field('prep_notes')} rows={2} placeholder={t('home.prep_notes_placeholder')} className="block w-full mt-0.5 resize-none focus:outline-none" />
        </label>
      </div>
      <button type="submit" disabled={!Object.keys(typed).length} className="btn-solid w-full mt-3 min-h-11">{t(saved ? 'home.meals_saved' : 'home.meals_btn_save')}</button>
    </form>
  )
}

export default function Home() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null)
  const chores = useAnswer('/household/tasks/{u}')
  const shopping = useAnswer('/household/shopping/{u}')
  const today = isoDay()

  const choreList = listOf(chores, chores?.tasks, (rows) => (
    <Rows>
      {rows.map((chore) => {
        const late = chore.next_due && chore.next_due < today
        const done = chore.last_done === today
        return (
          <Row key={chore.id} record={{ id: chore.id, name: chore.name }} title={chore.name} sub={[t(`home.cat_${chore.category}`, chore.category), t(`home.freq_${chore.frequency}`, chore.frequency)].join(', ')}
            valueSub={<span className={late ? 'font-semibold text-bad' : ''}>{done ? t('home.stat_done_today') : late ? t('home.overdue') : dayName(chore.next_due)}</span>}
            lead={<Tick label={t('today.finish', { name: chore.name })} done={done} onClick={() => change('PATCH', `/household/task/${chore.id}/done?frequency=${chore.frequency}`)} />} />
        )
      })}
    </Rows>
  ))

  const item = (thing) => (
    <Row key={thing.id} record={{ id: thing.id, name: thing.name }} title={<span className={thing.is_bought ? 'line-through text-dim' : ''}>{thing.name}</span>}
      sub={[t(`home.shop_cat_${thing.category}`, thing.category), thing.regular && t('home.item_regular').toLowerCase()].filter(Boolean).join(', ')} valueSub={thing.quantity !== '1' && thing.quantity}
      lead={<Tick label={t('home.buy', { name: thing.name })} done={thing.is_bought} onClick={() => change('PATCH', `/household/shopping/${thing.id}/${thing.is_bought ? 'unmark' : 'bought'}`)} />} />
  )
  const shoppingList = listOf(shopping, shopping?.items, (rows) => {
    const [needed, bought] = [false, true].map((is) => rows.filter((thing) => Boolean(thing.is_bought) === is))
    return (
      <>
        <Rows>{needed.map(item)}</Rows>
        {bought.length > 0 && (
          <Later title={t('home.shop_bought')} action={<button type="button" onClick={() => change('DELETE', '/household/shopping/{u}/clear-bought')} className="btn-text">{t('home.shop_clear')}</button>}>
            <Rows>{bought.map(item)}</Rows>
          </Later>
        )}
      </>
    )
  })

  return (
    <>
      <PanelPage topic="home" title={t('home.title')} sub={t('home.subtitle')} panels={[
        { key: 'chores', title: t('home.tab_tasks'), add: () => setForm('chore'), empty: [t('home.tasks_empty_title'), t('home.tasks_empty_sub')], body: choreList },
        { key: 'shopping', title: t('home.tab_shopping'), add: () => setForm('item'), empty: [t('home.shop_empty_title'), t('home.shop_empty_sub')], body: shoppingList },
        { key: 'meals', title: t('home.tab_meals'), body: <Meals /> },
      ]} />
      {form === 'chore' && (
        <FormSheet topic="home" title={t('home.task_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/household/task/{u}', v)} fields={[
          [{ name: 'name', type: 'title', label: t('home.task_name_placeholder'), required: true }],
          [
            { name: 'frequency', label: t('home.task_frequency'), options: FREQUENCY.map((key) => [key, t(`home.freq_${key}`)]) },
            { name: 'category', label: t('home.task_category'), options: CHORES.map((key) => [key, t(`home.cat_${key}`)]) },
          ],
        ]} />
      )}
      {form === 'item' && (
        <FormSheet topic="home" title={t('home.item_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/household/shopping/{u}', { ...v, quantity: v.quantity || '1' })} fields={[
          [{ name: 'name', type: 'title', label: t('home.item_name_placeholder'), required: true }],
          [
            { name: 'quantity', label: t('home.item_qty'), value: '1' },
            { name: 'category', label: t('home.task_category'), options: GOODS.map((key) => [key, t(`home.shop_cat_${key}`)]) },
            { name: 'regular', type: 'switch', label: t('home.item_regular'), value: false },
          ],
        ]} />
      )}
    </>
  )
}
