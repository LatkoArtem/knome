import { useEffect, useState } from 'react'
import { Banknote, Bitcoin, Building2, Car, Check, CreditCard, House, Landmark, Package, Plus, Receipt, Scale, Trash2, TrendingDown, TrendingUp } from 'lucide-react'
import i18n from 'i18next'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api, sendChange } from '../api'

const ASSET_CATS = ['cash', 'real_estate', 'investment', 'vehicle', 'crypto', 'other_asset']
const DEBT_CATS  = ['loan', 'credit_card', 'mortgage', 'other_debt']

const ICONS = {
  cash: Banknote, real_estate: Building2, investment: TrendingUp, vehicle: Car, crypto: Bitcoin, other_asset: Package,
  loan: Landmark, credit_card: CreditCard, mortgage: House, other_debt: Receipt,
}

function CategoryIcon({ category }) {
  const Icon = ICONS[category] ?? Package
  return <Icon className="w-5 h-5 shrink-0 text-zinc-400" />
}

function fmt(n, currency = 'UAH') {
  if (n == null) return '—'
  return `${n.toLocaleString(i18n.language === 'ua' ? 'uk-UA' : 'en-GB', { maximumFractionDigits: 0 })} ${currency}`
}

export default function NetWorth() {
  const { t } = useTranslation()
  const userId = useStore((s) => s.userId)

  const [summary, setSummary] = useState(null)
  const [assets,  setAssets]  = useState([])
  const [debts,   setDebts]   = useState([])
  const [tab,     setTab]     = useState('assets')

  const [showAsset, setShowAsset] = useState(false)
  const [showDebt,  setShowDebt]  = useState(false)
  const [saving,    setSaving]    = useState(false)

  const [aName,  setAName]  = useState('')
  const [aCat,   setACat]   = useState('cash')
  const [aVal,   setAVal]   = useState('')
  const [aCur,   setACur]   = useState('UAH')
  const [aNotes, setANotes] = useState('')

  const [dName,  setDName]  = useState('')
  const [dCat,   setDCat]   = useState('loan')
  const [dAmt,   setDAmt]   = useState('')
  const [dCur,   setDCur]   = useState('UAH')
  const [dRate,  setDRate]  = useState('')
  const [dDue,   setDDue]   = useState('')

  const load = () => {
    if (!userId) return
    api(`/networth/assets/${userId}`).then(r => r.ok ? r.json() : []).then(setAssets).catch(() => {})
    api(`/networth/debts/${userId}`).then(r => r.ok ? r.json() : []).then(setDebts).catch(() => {})
    api(`/networth/summary/${userId}`).then(r => r.ok ? r.json() : null).then(setSummary).catch(() => {})
  }
  useEffect(() => { load() }, [userId])

  const addAsset = async () => {
    if (!aName.trim() || !(aVal > 0) || saving) return
    setSaving(true)
    const ok = await sendChange('POST', `/networth/asset/${userId}`, { name: aName, category: aCat, value: parseFloat(aVal), currency: aCur, notes: aNotes })
    setSaving(false)
    if (!ok) return
    setShowAsset(false)
    setAName(''); setAVal(''); setANotes(''); setACat('cash'); setACur('UAH')
    load()
  }

  const addDebt = async () => {
    if (!dName.trim() || !(dAmt > 0) || saving) return
    setSaving(true)
    const ok = await sendChange('POST', `/networth/debt/${userId}`, {
      name: dName, category: dCat, amount: parseFloat(dAmt),
      currency: dCur, interest_rate: parseFloat(dRate || 0), due_date: dDue,
    })
    setSaving(false)
    if (!ok) return
    setShowDebt(false)
    setDName(''); setDAmt(''); setDRate(''); setDDue(''); setDCat('loan'); setDCur('UAH')
    load()
  }

  const deleteAsset = async (id) => {
    if (await sendChange('DELETE', `/networth/asset/${id}`)) load()
  }
  const deleteDebt = async (id) => {
    if (await sendChange('DELETE', `/networth/debt/${id}`)) load()
  }
  const markPaid = async (id) => {
    if (await sendChange('PATCH', `/networth/debt/${id}/paid`)) load()
  }

  // One row of totals for each currency: they are not added up
  const totals = summary?.by_currency?.length
    ? summary.by_currency
    : [{ currency: 'UAH', total_assets: 0, total_debts: 0, net_worth: 0 }]

  const activeDebts = debts.filter(d => !d.is_paid)
  const paidDebts   = debts.filter(d => d.is_paid)

  return (
    <div className="page-narrow">
      <div className="mb-6">
        <h1 className="page-title">{t('networth.title')}</h1>
        <p className="text-sm text-zinc-500 mt-0.5">{t('networth.subtitle')}</p>
      </div>

      {/* Net Worth summary */}
      <div className="card p-5 mb-4">
        <div className="flex items-center gap-2 mb-4">
          <div className="w-8 h-8 rounded-lg bg-blue-500/15 flex items-center justify-center">
            <Scale className="w-4 h-4 text-blue-400" />
          </div>
          <p className="section-label">{t('networth.net_worth_label')}</p>
        </div>
        <div className="space-y-5">
          {totals.map(({ currency, total_assets, total_debts, net_worth }) => (
            <div key={currency}>
              <div className="grid grid-cols-3 gap-3">
                <div className="bg-emerald-500/8 rounded-xl p-3.5 border border-white/[0.04]">
                  <p className="text-2xs text-zinc-500 mb-1.5">{t('networth.total_assets')}</p>
                  <p className="text-lg font-bold text-emerald-400 leading-none tabular-nums">{fmt(total_assets, currency)}</p>
                </div>
                <div className="bg-red-500/8 rounded-xl p-3.5 border border-white/[0.04]">
                  <p className="text-2xs text-zinc-500 mb-1.5">{t('networth.total_debts')}</p>
                  <p className="text-lg font-bold text-red-400 leading-none tabular-nums">{fmt(total_debts, currency)}</p>
                </div>
                <div className="bg-blue-500/8 rounded-xl p-3.5 border border-white/[0.04]">
                  <p className="text-2xs text-zinc-500 mb-1.5">{t('networth.net_worth_label')}</p>
                  <p className={`text-lg font-bold leading-none tabular-nums ${net_worth >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {fmt(net_worth, currency)}
                  </p>
                </div>
              </div>

              {/* Progress bar: assets vs debts */}
              {total_assets + total_debts > 0 && (
                <div className="mt-4">
                  <div className="h-1.5 bg-zinc-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-emerald-500 rounded-full transition-all duration-700"
                      style={{ width: `${total_assets / (total_assets + total_debts) * 100}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-2xs text-zinc-600 mt-1">
                    <span>{t('networth.total_assets')}</span>
                    <span>{t('networth.total_debts')}</span>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 bg-zinc-900 rounded-xl mb-4">
        {['assets', 'debts'].map(key => (
          <button key={key} onClick={() => setTab(key)}
            className={`flex-1 py-1.5 text-xs font-medium rounded-lg transition-all ${
              tab === key ? 'bg-zinc-700 text-zinc-100 shadow-sm' : 'text-zinc-500 hover:text-zinc-300'
            }`}>
            {key === 'assets'
              ? `${t('networth.tab_assets')} (${assets.length})`
              : `${t('networth.tab_debts')} (${activeDebts.length})`}
          </button>
        ))}
      </div>

      {/* Assets tab */}
      {tab === 'assets' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button onClick={() => { setShowAsset(!showAsset); setShowDebt(false) }} className="btn-primary text-xs">
              <Plus className="w-3.5 h-3.5" /> {t('networth.btn_add_asset')}
            </button>
          </div>

          {showAsset && (
            <div className="card p-5 animate-fade-in">
              <h3 className="text-sm font-medium text-zinc-200 mb-4">{t('networth.asset_form_title')}</h3>
              <div className="space-y-3">
                <input aria-label={t('networth.asset_name_placeholder')} value={aName} onChange={e => setAName(e.target.value)}
                  placeholder={t('networth.asset_name_placeholder')} className="input" />
                <div className="flex gap-2">
                  <select aria-label={t('action.category')} value={aCat} onChange={e => setACat(e.target.value)} className="input flex-1 bg-zinc-900 text-sm">
                    {ASSET_CATS.map(c => <option key={c} value={c}>{ASSET_ICONS[c]} {t(`networth.cat_${c}`)}</option>)}
                  </select>
                  <select aria-label={t('action.currency')} value={aCur} onChange={e => setACur(e.target.value)} className="input w-24 bg-zinc-900 text-sm">
                    {['UAH','USD','EUR'].map(c => <option key={c}>{c}</option>)}
                  </select>
                </div>
                <input aria-label={t('networth.asset_value')} type="number" min="0" value={aVal} onChange={e => setAVal(e.target.value)}
                  placeholder={t('networth.asset_value')} className="input" />
                <input aria-label={t('networth.asset_notes')} value={aNotes} onChange={e => setANotes(e.target.value)}
                  placeholder={t('networth.asset_notes')} className="input" />
                <div className="flex gap-2">
                  <button onClick={addAsset} disabled={saving || !aName.trim() || !(aVal > 0)} className="btn-primary flex-1">
                    {saving ? t('networth.btn_saving') : t('networth.asset_btn_save')}
                  </button>
                  <button onClick={() => setShowAsset(false)} className="btn-outline flex-1">{t('networth.btn_cancel')}</button>
                </div>
              </div>
            </div>
          )}

          <div className="card overflow-hidden">
            {assets.length ? (
              <ul className="divide-y divide-white/[0.04]">
                {assets.map(a => (
                  <li key={a.id} className="flex items-center gap-3 px-5 py-3.5 hover:bg-zinc-800/20 transition-colors group">
                    <CategoryIcon category={a.category} />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-zinc-200 font-medium">{a.name}</p>
                      <p className="text-2xs text-zinc-500">{t(`networth.cat_${a.category}`)}</p>
                    </div>
                    <div className="text-right shrink-0">
                      <p className="text-sm font-bold text-emerald-400 tabular-nums">{fmt(a.value, a.currency)}</p>
                    </div>
                    <button onClick={() => deleteAsset(a.id)} className="btn-icon shrink-0" aria-label={t('action.delete', { name: a.name })}><Trash2 className="w-4 h-4" /></button>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="empty-state">
                <TrendingUp className="w-8 h-8 text-zinc-700 mx-auto mb-2" />
                <p className="empty-state-title">{t('networth.asset_empty_title')}</p>
                <p className="empty-state-sub">{t('networth.asset_empty_sub')}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Debts tab */}
      {tab === 'debts' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button onClick={() => { setShowDebt(!showDebt); setShowAsset(false) }} className="btn-primary text-xs">
              <Plus className="w-3.5 h-3.5" /> {t('networth.btn_add_debt')}
            </button>
          </div>

          {showDebt && (
            <div className="card p-5 animate-fade-in">
              <h3 className="text-sm font-medium text-zinc-200 mb-4">{t('networth.debt_form_title')}</h3>
              <div className="space-y-3">
                <input aria-label={t('networth.debt_name_placeholder')} value={dName} onChange={e => setDName(e.target.value)}
                  placeholder={t('networth.debt_name_placeholder')} className="input" />
                <div className="flex gap-2">
                  <select aria-label={t('action.category')} value={dCat} onChange={e => setDCat(e.target.value)} className="input flex-1 bg-zinc-900 text-sm">
                    {DEBT_CATS.map(c => <option key={c} value={c}>{DEBT_ICONS[c]} {t(`networth.cat_${c}`)}</option>)}
                  </select>
                  <select aria-label={t('action.currency')} value={dCur} onChange={e => setDCur(e.target.value)} className="input w-24 bg-zinc-900 text-sm">
                    {['UAH','USD','EUR'].map(c => <option key={c}>{c}</option>)}
                  </select>
                </div>
                <div className="flex gap-2">
                  <input aria-label={t('networth.debt_amount')} type="number" min="0" value={dAmt} onChange={e => setDAmt(e.target.value)}
                    placeholder={t('networth.debt_amount')} className="input flex-1" />
                  <input aria-label={t('networth.debt_interest')} type="number" min="0" step="0.1" value={dRate} onChange={e => setDRate(e.target.value)}
                    placeholder={t('networth.debt_interest')} className="input w-28" />
                </div>
                <input type="date" aria-label={t('action.due')} value={dDue} onChange={e => setDDue(e.target.value)} className="input" />
                <div className="flex gap-2">
                  <button onClick={addDebt} disabled={saving || !dName.trim() || !(dAmt > 0)} className="btn-primary flex-1">
                    {saving ? t('networth.btn_saving') : t('networth.debt_btn_save')}
                  </button>
                  <button onClick={() => setShowDebt(false)} className="btn-outline flex-1">{t('networth.btn_cancel')}</button>
                </div>
              </div>
            </div>
          )}

          {/* Active debts */}
          <div className="card overflow-hidden">
            {activeDebts.length ? (
              <ul className="divide-y divide-white/[0.04]">
                {activeDebts.map(d => (
                  <li key={d.id} className="flex items-center gap-3 px-5 py-3.5 hover:bg-zinc-800/20 transition-colors group">
                    <CategoryIcon category={d.category} />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-zinc-200 font-medium">{d.name}</p>
                      <p className="text-2xs text-zinc-500">
                        {t(`networth.cat_${d.category}`)}
                        {d.interest_rate > 0 && ` · ${d.interest_rate}%`}
                        {d.due_date && ` · ${d.due_date}`}
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <p className="text-sm font-bold text-red-400 tabular-nums">{fmt(d.amount, d.currency)}</p>
                    </div>
                    <div className="flex items-center">
                      <button onClick={() => markPaid(d.id)} className="btn-icon shrink-0" aria-label={t('action.paid', { name: d.name })}><Check className="w-4 h-4" /></button>
                      <button onClick={() => deleteDebt(d.id)} className="btn-icon shrink-0" aria-label={t('action.delete', { name: d.name })}><Trash2 className="w-4 h-4" /></button>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="empty-state">
                <TrendingDown className="w-8 h-8 text-zinc-700 mx-auto mb-2" />
                <p className="empty-state-title">{t('networth.debt_empty_title')}</p>
                <p className="empty-state-sub">{t('networth.debt_empty_sub')}</p>
              </div>
            )}
          </div>

          {/* Paid debts */}
          {paidDebts.length > 0 && (
            <div className="card overflow-hidden opacity-75">
              <div className="px-5 py-2 border-b border-white/[0.04]">
                <p className="text-2xs text-zinc-600 uppercase tracking-wide">{t('networth.debt_btn_paid')} ({paidDebts.length})</p>
              </div>
              <ul className="divide-y divide-white/[0.03]">
                {paidDebts.map(d => (
                  <li key={d.id} className="flex items-center gap-3 px-5 py-3">
                    <CategoryIcon category={d.category} />
                    <p className="text-sm text-zinc-600 line-through flex-1">{d.name}</p>
                    <p className="text-xs text-zinc-700 tabular-nums">{fmt(d.amount, d.currency)}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
