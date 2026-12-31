import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isoDay, localDate } from '../dates'
import { number, shortDate } from '../format'
import { change, useAnswer, useChoice } from '../records'
import { FormSheet } from '../components/Sheet'
import { AddButton, Editable, Empty, Failed, Page, Row, Rows, Segmented, Skeleton } from '../components/ui'

const NEXT = { planned: 'ongoing', ongoing: 'done' }
const daysTo = (day) => Math.round((localDate(day) - localDate(isoDay())) / 864e5)

/* The nearest trip in large: how many days are left */
function Ahead({ trip }) {
  const { t } = useTranslation()
  const left = daysTo(trip.date_start)
  return (
    <section className="rounded-card p-5 bg-topic-solid text-white">
      <h2 className="text-sm font-semibold">{t('trips.next')}</h2>
      <p className="mt-1 text-3xl font-bold break-words">{trip.destination}</p>
      <p className="mt-3 flex items-end justify-between gap-4">
        <span>{[shortDate(trip.date_start), trip.date_end && shortDate(trip.date_end)].filter(Boolean).join(' – ')}</span>
        <b className="text-xl font-bold tabular-nums">{left ? t('time.in_days', { n: left }) : t('time.today')}</b>
      </p>
    </section>
  )
}

export default function Trips() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const [filter, setFilter] = useChoice('trips', 'all')
  const answer = useAnswer('/trips/{u}')
  const trips = answer?.trips ?? []
  const shown = trips.filter((trip) => filter === 'all' || trip.status === filter)
  const next = trips.filter((trip) => trip.status === 'planned' && trip.date_start >= isoDay()).sort((a, b) => (a.date_start < b.date_start ? -1 : 1))[0]

  return (
    <Page topic="trips" title={t('trips.title')} sub={t('trips.subtitle')} action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>} aside={next && <Ahead trip={next} />}>
      {answer === null ? <Skeleton heights={[200]} /> : answer === false ? <Failed onAgain={() => window.location.reload()} /> : !trips.length ? <Empty topic="trips" title={t('trips.empty_title')}>{t('trips.empty_sub')}</Empty> : (
        <div className="space-y-4 order-3 min-w-0">
          <Segmented label={t('trips.filter')} options={['all', 'planned', 'ongoing', 'done'].map((key) => [key, t(`trips.filter_${key}`)])} value={filter} onChange={setFilter} />
          <Editable title={t('trips.list')}>
            {shown.length ? (
              <Rows>
                {shown.map((trip) => (
                  <Row key={trip.id} record={{ id: trip.id, name: trip.destination }} title={trip.destination} value={trip.budget > 0 && `${number(trip.budget)} ${trip.currency}`} valueSub={t(`trips.status_${trip.status}`)}
                    sub={[[trip.date_start, trip.date_end].filter(Boolean).map((day) => shortDate(day)).join(' – '), trip.notes].filter(Boolean).join('. ')}
                    end={NEXT[trip.status] && <button type="button" onClick={() => change('PATCH', `/trips/trip/${trip.id}/status`, { status: NEXT[trip.status] })} aria-label={`${t(`trips.to_${NEXT[trip.status]}`)}: ${trip.destination}`} className="btn-text mr-2">{t(`trips.to_${NEXT[trip.status]}`)}</button>} />
                ))}
              </Rows>
            ) : <p className="card px-4 py-5 text-dim">{t('trips.none')}</p>}
          </Editable>
        </div>
      )}
      {form && (
        <FormSheet topic="trips" title={t('trips.form_title')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/trips/trip/{u}', { ...v, budget: v.budget ?? 0 })} fields={[
          [{ name: 'destination', type: 'title', label: t('trips.dest_placeholder'), required: true }],
          [{ name: 'date_start', type: 'date', label: t('trips.date_start') }, { name: 'date_end', type: 'date', label: t('trips.date_end') }],
          [
            { name: 'budget', type: 'number', label: t('trips.budget'), min: 0, placeholder: '0' },
            { name: 'currency', label: t('trips.currency'), options: ['UAH', 'USD', 'EUR', 'GBP', 'PLN'].map((c) => [c, c]) },
          ],
          [{ name: 'notes', type: 'long', label: t('trips.notes'), placeholder: t('trips.notes_placeholder') }],
        ]} />
      )}
    </Page>
  )
}
