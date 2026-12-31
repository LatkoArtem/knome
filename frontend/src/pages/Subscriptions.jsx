import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { dayName, number } from '../format'
import { change, useAnswer } from '../records'
import { FormSheet } from '../components/Sheet'
import { AddButton, Bar, Editable, Empty, Failed, Figure, Page, Row, Rows, Skeleton } from '../components/ui'

const CYCLES = ['monthly', 'yearly', 'weekly']
const CATEGORIES = ['entertainment', 'productivity', 'health', 'education', 'cloud', 'other']
const aMonth = ({ amount, billing_cycle: cycle }) => (cycle === 'yearly' ? amount / 12 : cycle === 'weekly' ? amount * 4.33 : amount)

export default function Subscriptions() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const answer = useAnswer('/subscriptions/{u}')
  const list = [...(answer?.subscriptions ?? [])].sort((a, b) => (a.next_billing < b.next_billing ? -1 : 1))
  const totals = {} // from the rows, so that a deleted one leaves the sum at once
  for (const sub of list) totals[sub.currency] = (totals[sub.currency] ?? 0) + aMonth(sub)

  return (
    <Page topic="subscriptions" title={t('subscriptions.title')} sub={t('subscriptions.subtitle')} action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>}>
      {answer === null ? <Skeleton heights={[120, 200]} /> : answer === false ? <Failed onAgain={() => window.location.reload()} /> : !list.length
        ? <Empty topic="subscriptions" title={t('subscriptions.list_empty_title')}>{t('subscriptions.list_empty_sub')}</Empty> : (
          <>
            <section className="card p-4 sm:p-5 grid gap-x-10 gap-y-4 lg:grid-cols-[14rem_1fr] items-center">
              <div>
                <h2 className="text-sm font-medium text-dim">{t('subscriptions.monthly_total')}</h2>
                <p className="flex flex-wrap gap-x-6">{Object.entries(totals).map(([code, sum]) => <Figure key={code} parts={[[number(sum), code]]} />)}</p>
                <p className="text-sm text-dim">{t('subscriptions.yearly_total', { sum: Object.entries(totals).map(([code, sum]) => `${number(sum * 12)} ${code}`).join(', ') })}</p>
              </div>
              <ul aria-label={t('subscriptions.share')} className="space-y-3">
                {[...list].sort((a, b) => aMonth(b) - aMonth(a)).map((sub) => (
                  <li key={sub.id}>
                    <p className="flex gap-3 mb-1"><span className="flex-1 min-w-0">{sub.name}</span><span className="font-semibold tabular-nums">{number(aMonth(sub))} <span className="text-sm font-normal text-dim">{sub.currency}</span></span></p>
                    <Bar part={aMonth(sub) / totals[sub.currency]} label={`${sub.name}: ${number((aMonth(sub) / totals[sub.currency]) * 100)}%`} />
                  </li>
                ))}
              </ul>
            </section>
            <Editable title={t('subscriptions.next')} className="order-3 min-w-0">
              <Rows>
                {list.map((sub) => (
                  <Row key={sub.id} record={{ id: sub.id, name: sub.name }} title={sub.name} sub={[t(`subscriptions.cat_${sub.category}`, sub.category), sub.next_billing && dayName(sub.next_billing)].filter(Boolean).join(', ')}
                    value={`${number(sub.amount, 2)} ${sub.currency}`} valueSub={t(`subscriptions.cycle_${sub.billing_cycle}`, sub.billing_cycle)} />
                ))}
              </Rows>
            </Editable>
          </>
        )}
      {form && (
        <FormSheet topic="subscriptions" title={t('subscriptions.new')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/subscriptions/{u}', v)} fields={[
          [{ name: 'name', type: 'title', label: t('subscriptions.form_name_placeholder'), required: true }],
          [
            { name: 'amount', type: 'number', label: t('subscriptions.form_amount'), min: 0.01, required: true, placeholder: '0' },
            { name: 'currency', label: t('action.currency'), options: ['UAH', 'USD', 'EUR'].map((c) => [c, c]) },
            { name: 'billing_cycle', label: t('subscriptions.cycle'), options: CYCLES.map((c) => [c, t(`subscriptions.cycle_${c}`)]) },
          ],
          [
            { name: 'next_billing', type: 'date', label: t('action.next_payment') },
            { name: 'category', label: t('action.category'), options: CATEGORIES.map((c) => [c, t(`subscriptions.cat_${c}`)]) },
          ],
        ]} />
      )}
    </Page>
  )
}
