/* The forms of the records from the chat. The same form adds a record and corrects one that is already saved */
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { catName } from '../i18n'
import { number, words } from '../format'
import { change, remove } from '../records'
import { FormSheet } from './Sheet'

export const CATEGORIES = ['їжа', 'транспорт', 'розваги', 'навчання', "здоров'я", 'комунальні', 'одяг', 'інше']
const ten = (value) => `${number(value)} / 10`

/* fields(t, record): `record` is the saved one or undefined. The server can change only the fields of EDITABLE in graph/queries.py */
const FORMS = {
  Transaction: {
    topic: 'money', title: 'finance.form_title', path: '/finance/transaction/{u}',
    fields: (t, record) => [
      [
        { name: 'amount', label: t('finance.amount_label'), type: 'number', min: 0.01, required: true, placeholder: '0' },
        { name: 'currency', label: t('action.currency'), options: ['UAH', 'USD', 'EUR'].map((c) => [c, c]) },
      ],
      [
        { name: 'description', type: 'title', label: t('finance.desc_placeholder') },
        { name: 'category', label: t('action.category'), options: [...(record ? [] : [['', t('finance.auto_category')]]), ...CATEGORIES.map((c) => [c, catName(t, c)])] },
      ],
    ],
    send: (v) => ({ ...v, category: v.category || null }),
  },
  // The sleep, the mood and the energy are one record. What is not named stays empty
  CheckIn: {
    topic: 'sleep', title: 'health.checkin_title', path: '/health-domain/checkin/{u}',
    fields: (t) => [
      [{ name: 'sleep_hours', label: t('health.sleep_label'), type: 'range', optional: true, min: 0, max: 12, step: 0.25, say: (v) => words('sleep', v * 60) }],
      ['mood', 'energy'].map((name) => ({ name, label: t(`health.${name}_label`), type: 'range', optional: true, min: 1, max: 10, step: 1, say: ten })),
      [{ name: 'notes', label: t('health.notes_label'), type: 'long', placeholder: t('health.notes_placeholder') }],
    ],
    // The note of a message is the message itself: its numbers are on the sliders now, the other words stay
    start: (r) => ({ ...r, notes: (r.notes ?? '').split(/[,.;]\s+/).filter((part) => !/\d/.test(part)).join(', ') }),
    ready: (v) => [v.sleep_hours, v.mood, v.energy].some((value) => value !== null) || Boolean(v.notes.trim()),
  },
  FoodEntry: {
    topic: 'health', title: 'health.food_title', path: '/health-domain/food/{u}', note: 'health.food_note',
    fields: (t) => [
      [{ name: 'name', type: 'title', label: t('health.food_name'), required: true }],
      [{ name: 'calories', type: 'number', label: t('health.food_calories'), min: 0, unit: t('unit.kcal'), placeholder: '–' }],
    ],
  },
  LearningSession: {
    topic: 'learning', title: 'learning.session_form_title', path: '/learning/session/{u}',
    fields: (t, record) => [
      !record && [{ name: 'topic', type: 'title', label: t('learning.session_placeholder') }],
      [{ name: record ? 'duration' : 'duration_min', type: 'range', label: record?.topic_id || t('learning.session_duration'), min: 5, max: 180, step: 5, value: 30, say: (v) => words('study', v) }],
    ],
  },
  WorkoutSession: {
    topic: 'workout', title: 'workout.form_title', path: '/workout/session/{u}',
    fields: (t, record) => [
      [
        { name: 'duration', type: 'range', label: t('workout.duration_label'), min: 5, max: 180, step: 5, ...(record ? { optional: true } : { value: 45 }), say: (v) => words('workout', v) },
        !record && { name: 'rating', type: 'range', label: t('workout.rating_label'), min: 0, max: 5, step: 1, value: 0, say: (v) => (v ? `${v} / 5` : t('workout.no_rating')) },
      ],
      [
        !record && { name: 'exercises', type: 'long', label: t('workout.exercises_label'), placeholder: t('workout.exercises_placeholder') },
        { name: 'notes', type: 'long', rows: 2, label: t('workout.notes_label'), placeholder: t('workout.notes_placeholder') },
      ],
    ],
    send: ({ exercises, ...v }) => ({ ...v, exercises: exercises.split('\n').map((name) => name.trim()).filter(Boolean).map((name) => ({ name })) }),
  },
}
export const canEdit = (type) => type in FORMS

/* The category that the server would choose for this description */
function CategoryHint({ description, category }) {
  const { t } = useTranslation()
  const [hint, setHint] = useState('')
  useEffect(() => {
    setHint('')
    if (category || description.trim().length < 3) return
    const timer = setTimeout(async () => {
      const res = await api('/finance/classify', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ description }),
      }).catch(() => null)
      if (res?.ok) setHint((await res.json()).category)
    }, 400)
    return () => clearTimeout(timer)
  }, [description, category])
  return <p role="status" className="min-h-5 px-4 text-sm text-dim">{hint && <>{t('finance.hint_category')} <b className="font-semibold text-topic">{catName(t, hint)}</b></>}</p>
}

/* `record`: the saved one, with its `name` for the list of deleted things. `more`: what the page adds to a new record */
export default function RecordForm({ type, record, name, topic, more, onClose }) {
  const { t } = useTranslation()
  const { fields, title, path, note, start = (r) => r, send = (v) => v, ready, ...form } = FORMS[type]
  return (
    <FormSheet topic={topic ?? form.topic} title={t(record ? 'ui.edit_record' : title)} note={note && t(note)} ready={ready} onClose={onClose}
      fields={fields(t, record).filter(Boolean)} start={record && start(record)}
      onSave={(v) => (record ? change('PATCH', `/record/${record.id}`, v) : change('POST', path, { ...send(v), ...more }))}>
      {(values, close) => (record
        ? <button type="button" onClick={() => { close(); remove(record.id, name) }} className="card row justify-center font-semibold text-bad">{t('ui.delete')}</button>
        : type === 'Transaction' && <CategoryHint {...values} />)}
    </FormSheet>
  )
}
