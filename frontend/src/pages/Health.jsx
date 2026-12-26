import { useEffect, useState } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api'
import { IllustrationHealth } from '../components/Illustrations'

/* Styled range slider — accent color via inline style on track fill */
function Slider({ label, value, onChange, min = 1, max = 10, thumbColor = '#3b82f6' }) {
  const pct = ((value - min) / (max - min)) * 100
  const trackStyle = {
    background: `linear-gradient(to right, ${thumbColor} ${pct}%, #27272a ${pct}%)`,
  }
  return (
    <div>
      <div className="flex items-center justify-between mb-2.5">
        <label className="text-sm font-medium text-zinc-300">{label}</label>
        <span className="text-sm font-bold text-zinc-100 tabular-nums">
          {value}<span className="text-zinc-500 font-normal text-xs">/{max}</span>
        </span>
      </div>
      <input
        type="range" min={min} max={max} value={value}
        onChange={e => onChange(Number(e.target.value))}
        style={trackStyle}
        className="w-full cursor-pointer"
      />
      <div className="flex justify-between text-2xs text-zinc-700 mt-1">
        <span>{min}</span><span>{max}</span>
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════ */
export default function Health() {
  const { t } = useTranslation()
  const userId = useStore((s) => s.userId)
  const [data,   setData]   = useState(null)
  const [sleep,  setSleep]  = useState(7)
  const [mood,   setMood]   = useState(7)
  const [energy, setEnergy] = useState(7)
  const [notes,  setNotes]  = useState('')
  const [saving, setSaving] = useState(false)
  const [saved,  setSaved]  = useState(false)

  const load = () => {
    if (!userId) return
    api(`/health-domain/summary/${userId}`)
      .then(r => r.ok ? r.json() : null).then(setData).catch(() => {})
  }
  useEffect(() => { load() }, [userId])

  const saveCheckin = async () => {
    if (saving) return
    setSaving(true)
    await api(`/health-domain/checkin/${userId}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sleep_hours: sleep, mood, energy, notes }),
    })
    setSaving(false); setSaved(true); setNotes('')
    setTimeout(() => setSaved(false), 3000)
    load()
  }

  const moodEmoji   = mood <= 3 ? '😔' : mood <= 5 ? '😐' : mood <= 7 ? '🙂' : '😊'
  const sleepStatus = sleep < 6
    ? { text: t('health.sleep_low'), c: 'text-red-400' }
    : sleep < 7
      ? { text: t('health.sleep_ok'), c: 'text-amber-400' }
      : { text: t('health.sleep_great'), c: 'text-emerald-400' }

  const sleepPct = Math.min((sleep / 12) * 100, 100)
  const sleepTrack = {
    background: `linear-gradient(to right, #3b82f6 ${sleepPct}%, #27272a ${sleepPct}%)`,
  }

  return (
    <div className="page-narrow">
      <div className="mb-6">
        <h1 className="page-title">{t('health.title')}</h1>
        <p className="text-sm text-zinc-500 mt-0.5">{t('health.subtitle')}</p>
      </div>

      <div className="grid sm:grid-cols-2 gap-4">

        {/* ── Check-in form ── */}
        <div className="card accent-health p-5 sm:row-span-2">
          <div className="flex items-center gap-2 mb-5">
            <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse-soft" />
            <h2 className="text-sm font-semibold text-zinc-200">{t('health.checkin_title')}</h2>
          </div>

          <div className="space-y-6">
            {/* Sleep */}
            <div>
              <div className="flex items-center justify-between mb-2.5">
                <label className="text-sm font-medium text-zinc-300">{t('health.sleep_label')}</label>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-zinc-100 tabular-nums">
                    {sleep}<span className="text-zinc-500 font-normal text-xs">{t('health.stat_unit_h')}</span>
                  </span>
                  <span className={`text-2xs font-semibold px-1.5 py-0.5 rounded-full bg-zinc-800 ${sleepStatus.c}`}>
                    {sleepStatus.text}
                  </span>
                </div>
              </div>
              <input type="range" min={0} max={12} step={0.5} value={sleep}
                onChange={e => setSleep(Number(e.target.value))}
                style={sleepTrack} className="w-full cursor-pointer" />
              <div className="flex justify-between text-2xs text-zinc-700 mt-1"><span>0</span><span>12{t('health.stat_unit_h')}</span></div>
            </div>

            <Slider label={`${moodEmoji} ${t('health.mood_label')}`}  value={mood}   onChange={setMood}   thumbColor="#f43f5e" />
            <Slider label={`⚡ ${t('health.energy_label')}`}          value={energy} onChange={setEnergy} thumbColor="#f59e0b" />

            <div>
              <label className="block text-sm font-medium text-zinc-300 mb-2">{t('health.notes_label')}</label>
              <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={3}
                placeholder={t('health.notes_placeholder')}
                className="input" />
            </div>

            <button onClick={saveCheckin} disabled={saving} className="btn-primary w-full py-2.5">
              {saving ? (
                <span className="flex items-center gap-2 justify-center">
                  <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  {t('health.btn_saving')}
                </span>
              ) : saved
                ? <span className="text-emerald-300">{t('health.btn_saved')}</span>
                : t('health.btn_save')
              }
            </button>
          </div>
        </div>

        {/* ── Stats ── */}
        <div className="card p-5">
          <div className="flex items-center gap-2 mb-4">
            <span className="w-2 h-2 rounded-full bg-emerald-500" />
            <h2 className="text-sm font-semibold text-zinc-200">{t('health.stats_title')}</h2>
          </div>
          {data ? (
            <div className="grid grid-cols-2 gap-2.5">
              {[
                { label: t('health.stat_mood'),    value: data.avg_mood_7d,                        unit: '/10',  color: 'text-rose-400', bg: 'bg-rose-500/8' },
                { label: t('health.stat_sleep'),   value: data.avg_sleep_7d,                        unit: t('health.stat_unit_h'),    color: 'text-blue-400', bg: 'bg-blue-500/8' },
                { label: t('health.stat_checkin'), value: data.checkin_count,                       unit: '', color: 'text-emerald-400', bg: 'bg-emerald-500/8' },
                { label: t('health.stat_cal'),     value: data.avg_calories_7d?.toFixed(0) || '—', unit: t('health.unit_kcal'), color: 'text-amber-400', bg: 'bg-amber-500/8' },
              ].map(({ label, value, unit, color, bg }) => (
                <div key={label} className={`${bg} rounded-xl p-3.5 border border-white/[0.04]`}>
                  <p className="text-2xs text-zinc-500 mb-2">{label}</p>
                  <p className={`text-2xl font-bold ${color} leading-none`}>
                    {value ?? '—'}
                    {value != null && value !== '—' && <span className="text-xs font-normal text-zinc-600 ml-0.5">{unit}</span>}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state py-4">
              <IllustrationHealth />
              <p className="empty-state-title">{t('health.empty_title')}</p>
              <p className="empty-state-sub">{t('health.empty_sub')}</p>
            </div>
          )}
        </div>

        {/* ── Trend chart ── */}
        {data?.recent_checkins?.length > 1 && (
          <div className="card p-5 sm:col-span-2">
            <p className="section-label mb-4">{t('health.trend_title')}</p>
            <ResponsiveContainer width="100%" height={140}>
              <LineChart
                data={[...data.recent_checkins].reverse().map(c => ({
                  date: c.date?.slice(5, 10),
                  mood: c.mood,
                  sleep: c.sleep_hours,
                }))}
                margin={{ top: 4, right: 4, left: -20, bottom: 0 }}
              >
                <XAxis dataKey="date" tick={{ fill: '#8b8b95', fontSize: 10 }} tickLine={false} axisLine={false} />
                <YAxis domain={[0, 10]} tick={{ fill: '#8b8b95', fontSize: 10 }} tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{ background: '#18181b', border: '1px solid rgba(255,255,255,0.06)', borderRadius: 8, fontSize: 12 }}
                  labelStyle={{ color: '#a1a1aa' }}
                  cursor={{ stroke: 'rgba(255,255,255,0.06)' }}
                />
                <Legend wrapperStyle={{ fontSize: 11, color: '#8b8b95', paddingTop: 8 }} />
                <Line connectNulls type="monotone" dataKey="mood"  stroke="#f43f5e" strokeWidth={2} dot={{ r: 3, fill: '#f43f5e', strokeWidth: 0 }} name={t('health.stat_mood')} />
                <Line connectNulls type="monotone" dataKey="sleep" stroke="#3b82f6" strokeWidth={2} dot={{ r: 3, fill: '#3b82f6', strokeWidth: 0 }} name={t('health.chart_sleep')} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* ── History ── */}
        <div className="card overflow-hidden sm:col-span-2">
          <div className="px-5 py-3 border-b border-white/[0.06] flex items-center justify-between">
            <p className="section-label">{t('health.history_title')}</p>
            <span className="text-2xs text-zinc-600 tabular-nums">{data?.checkin_count ?? 0}</span>
          </div>
          {data?.recent_checkins?.length ? (
            <ul className="divide-y divide-white/[0.04]">
              {data.recent_checkins.slice(0, 6).map((c, i) => (
                <li key={i} className="flex items-center justify-between px-5 py-3 hover:bg-zinc-800/20 transition-colors">
                  <span className="text-xs text-zinc-500 tabular-nums shrink-0">{c.date?.slice(0, 10)}</span>
                  <div className="flex items-center gap-3 text-xs font-medium">
                    {c.sleep_hours != null && <span className="text-blue-400">🌙 {c.sleep_hours}{t('health.stat_unit_h')}</span>}
                    {c.mood != null && <span className="text-rose-400">❤️ {c.mood}</span>}
                    {c.energy != null && <span className="text-amber-400">⚡ {c.energy}</span>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-5 py-8 text-center text-sm text-zinc-600">
              {t('health.history_empty')}
            </p>
          )}
        </div>

      </div>
    </div>
  )
}
