import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { number, shortDate } from '../format'
import { change, useAnswer } from '../records'
import PanelPage, { listOf } from '../components/Panels'
import { FormSheet } from '../components/Sheet'
import { Figure, Row, Rows } from '../components/ui'

const ASSETS = ['cash', 'real_estate', 'investment', 'vehicle', 'crypto', 'other_asset']
const DEBTS = ['loan', 'credit_card', 'mortgage', 'other_debt']
const CURRENCIES = ['UAH', 'USD', 'EUR'].map((c) => [c, c])

/* Each currency on its own: what is owned, what is owed and the difference */
function Total({ currency, owned, owed }) {
  const { t } = useTranslation()
  return (
    <section className="card p-5">
      <h2 className="text-sm font-medium text-dim">{t('networth.net_worth_label')}</h2>
      <Figure parts={[[number(owned - owed), currency]]} />
      <div role="img" aria-label={`${t('networth.total_assets')}: ${number(owned)} ${currency}. ${t('networth.total_debts')}: ${number(owed)} ${currency}`} className="flex gap-0.5 h-3 mt-4 rounded-full overflow-hidden">
        <span className="bg-topic-mark" style={{ flexGrow: owned }} /><span className="bg-dim/50" style={{ flexGrow: owed }} />
      </div>
      <p className="flex flex-wrap justify-between gap-x-6 mt-2 text-sm">
        {[['bg-topic-mark', 'total_assets', owned], ['bg-dim/50', 'total_debts', owed]].map(([color, key, sum]) => (
          <span key={key} className="inline-flex items-center gap-2"><span className={`w-2.5 h-2.5 rounded-[3px] ${color}`} />{t(`networth.${key}`)} <b className="font-semibold tabular-nums">{number(sum)}</b></span>
        ))}
      </p>
    </section>
  )
}

export default function NetWorth() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null)
  const assets = useAnswer('/networth/assets/{u}')
  const debts = useAnswer('/networth/debts/{u}')
  const category = (key) => t(`networth.cat_${key}`, key)

  const totals = {} // from the rows, so that a deleted one leaves the sum at once
  for (const a of assets || []) (totals[a.currency] ??= { owned: 0, owed: 0 }).owned += a.value
  for (const d of debts || []) (totals[d.currency] ??= { owned: 0, owed: 0 }).owed += d.amount

  return (
    <>
      <PanelPage topic="networth"
        top={assets && debts && Object.keys(totals).length > 0 && <div className="grid gap-4">{Object.entries(totals).map(([code, sums]) => <Total key={code} currency={code} {...sums} />)}</div>}
        panels={[
          { key: 'assets', title: t('networth.tab_assets'), add: () => setForm('asset'), empty: [t('networth.asset_empty_title'), t('networth.asset_empty_sub')],
            body: listOf(assets, assets, (rows) => <Rows>{rows.map((a) => <Row key={a.id} record={{ id: a.id, name: a.name }} title={a.name} sub={[category(a.category), a.notes].filter(Boolean).join('. ')} value={`${number(a.value)} ${a.currency}`} />)}</Rows>) },
          { key: 'debts', title: t('networth.tab_debts'), add: () => setForm('debt'), empty: [t('networth.debt_empty_title'), t('networth.debt_empty_sub')],
            body: listOf(debts, debts, (rows) => (
              <Rows>
                {/* On a phone the button takes the place of the sum, so the sum stands under the name */}
                {rows.map((d) => (
                  <Row key={d.id} record={{ id: d.id, name: d.name }} value={<span className="max-sm:hidden">{number(d.amount)} {d.currency}</span>}
                    title={<>{d.name}<span className="sm:hidden block font-semibold tabular-nums">{number(d.amount)} {d.currency}</span></>}
                    sub={[category(d.category), d.interest_rate > 0 && `${number(d.interest_rate, 1)}%`, d.due_date && t('goals.until', { day: shortDate(d.due_date) })].filter(Boolean).join(', ')}
                    end={<button type="button" onClick={() => change('PATCH', `/networth/debt/${d.id}/paid`)} aria-label={t('action.paid', { name: d.name })} className="btn-soft mr-3">{t('networth.debt_btn_paid')}</button>} />
                ))}
              </Rows>
            )) },
        ]} />
      {form === 'asset' && (
        <FormSheet topic="networth" title={t('networth.asset_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/networth/asset/{u}', v)} fields={[
          [{ name: 'name', type: 'title', label: t('networth.asset_name_placeholder'), required: true }],
          [
            { name: 'value', type: 'number', label: t('networth.asset_value'), min: 0, required: true, placeholder: '0' },
            { name: 'currency', label: t('action.currency'), options: CURRENCIES },
            { name: 'category', label: t('action.category'), options: ASSETS.map((c) => [c, category(c)]) },
          ],
          [{ name: 'notes', type: 'long', rows: 2, label: t('networth.asset_notes') }],
        ]} />
      )}
      {form === 'debt' && (
        <FormSheet topic="networth" title={t('networth.debt_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/networth/debt/{u}', { ...v, interest_rate: v.interest_rate ?? 0 })} fields={[
          [{ name: 'name', type: 'title', label: t('networth.debt_name_placeholder'), required: true }],
          [
            { name: 'amount', type: 'number', label: t('networth.debt_amount'), min: 0.01, required: true, placeholder: '0' },
            { name: 'currency', label: t('action.currency'), options: CURRENCIES },
            { name: 'category', label: t('action.category'), options: DEBTS.map((c) => [c, category(c)]) },
          ],
          [
            { name: 'interest_rate', type: 'number', label: t('networth.debt_interest'), min: 0, unit: '%', placeholder: '0' },
            { name: 'due_date', type: 'date', label: t('action.due') },
          ],
        ]} />
      )}
    </>
  )
}
