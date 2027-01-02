import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Pause, Play, RotateCcw } from 'lucide-react'
import { isoDay } from '../dates'
import { dayName } from '../format'
import { change } from '../records'
import { FormSheet } from '../components/Sheet'
import TopicPage from '../components/Topic'
import { AddButton, Editable, Row, Rows, Section, Segmented, Tick } from '../components/ui'

const MINUTES = { focus: 25, break: 5 }
const PRIORITIES = [[3, 'medium'], [2, 'low'], [4, 'high'], [5, 'critical']]
const mark = (task, status) => change('PATCH', `/productivity/task/${task.id}/status`, { status })

function Timer({ tasks }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState('focus')
  const [seconds, setSeconds] = useState(MINUTES.focus * 60)
  const [running, setRunning] = useState(false)
  const [task, setTask] = useState('')
  const total = MINUTES[mode] * 60

  useEffect(() => {
    if (!running) return
    const end = Date.now() + seconds * 1000 // by the clock: a browser slows down the ticks of a hidden tab
    const timer = setInterval(() => {
      const left = Math.max(0, Math.round((end - Date.now()) / 1000))
      setSeconds(left)
      if (left > 0) return
      clearInterval(timer)
      setRunning(false)
      change('POST', '/productivity/pomodoro/{u}', { duration: MINUTES[mode], completed: mode === 'focus', task_id: task })
    }, 1000)
    return () => clearInterval(timer)
  }, [running, mode, task])

  const start = (next) => { setRunning(false); setMode(next); setSeconds(MINUTES[next] * 60) }
  const play = () => {
    if (!seconds) setSeconds(total) // the last one is over: a new one from the start
    setRunning(!running)
  }

  return (
    <Section title={t('productivity.timer')}>
      <div className="card p-4">
        <Segmented label={t('productivity.timer')} options={[['focus', t('productivity.timer_work')], ['break', t('productivity.timer_break')]]} value={mode} onChange={start} />
        <div className="relative w-40 h-40 mx-auto mt-5">
          <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90" aria-hidden="true">
            <circle cx="50" cy="50" r="45" fill="none" stroke="var(--fill)" strokeWidth="6" />
            <circle cx="50" cy="50" r="45" fill="none" stroke="var(--mark)" strokeWidth="6" strokeLinecap="round" pathLength="1" strokeDasharray="1"
              strokeDashoffset={seconds / total} opacity={seconds < total ? 1 : 0} style={{ transition: 'stroke-dashoffset 1s linear' }} />
          </svg>
          <p role="timer" className="absolute inset-0 flex items-center justify-center text-3xl font-bold tabular-nums">
            {String(Math.floor(seconds / 60)).padStart(2, '0')}:{String(seconds % 60).padStart(2, '0')}
          </p>
        </div>
        <div className="flex justify-center items-center gap-3 mt-4">
          <button type="button" onClick={() => start(mode)} aria-label={t('action.reset')} className="btn-icon"><RotateCcw className="w-5 h-5" /></button>
          <button type="button" onClick={play} className="btn-solid min-w-32 min-h-11">
            {running ? <Pause className="w-4 h-4" fill="currentColor" aria-hidden="true" /> : <Play className="w-4 h-4" fill="currentColor" aria-hidden="true" />}{t(running ? 'action.pause' : 'action.start')}
          </button>
          <span className="w-10" />
        </div>
        {tasks.length > 0 && (
          <select aria-label={t('productivity.timer_task')} value={task} onChange={(e) => setTask(e.target.value)} className="block w-full mt-4 px-3 rounded-xl bg-fill text-sm truncate cursor-pointer">
            <option value="">{t('productivity.timer_no_task')}</option>
            {tasks.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
          </select>
        )}
      </div>
    </Section>
  )
}

function Active({ tasks }) {
  const { t } = useTranslation()
  if (!tasks.length) return <Section title={t('productivity.tasks_title')}><p className="card px-4 py-5 text-dim">{t('productivity.tasks_empty_sub')}</p></Section>
  return (
    <Editable title={t('productivity.tasks_title')} className="min-w-0">
      <Rows limit={10}>
        {tasks.map((task) => {
          const late = task.due_date && task.due_date < isoDay()
          const important = { 5: ['critical', 'text-bad'], 4: ['high', 'text-topic'] }[task.priority]
          return (
            <Row key={task.id} record={{ id: task.id, name: task.title }} lead={<Tick label={t('today.finish', { name: task.title })} onClick={() => mark(task, 'done')} />} title={task.title}
              sub={(task.project || important) && <>{important && <span data-topic="learning" className={`font-semibold ${important[1]}`}>{t(`productivity.priority_${important[0]}`)}</span>}{important && task.project && ', '}{task.project}</>}
              valueSub={task.due_date && <span className={late ? 'font-semibold text-bad' : ''}>{late ? t('productivity.late', { day: dayName(task.due_date) }) : dayName(task.due_date)}</span>} />
          )
        })}
      </Rows>
    </Editable>
  )
}

export default function Productivity() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  return (
    <>
      <TopicPage topic="tasks" metrics={['done', 'focus']} empty="productivity.done_empty" action={<AddButton onClick={() => setForm(true)}>{t('productivity.btn_add')}</AddButton>}
        before={(data) => <Active tasks={data.tasks} />} extras={(data) => <Timer tasks={data.tasks} />}
        lead={(r) => r.type === 'Task' && <Tick done label={t('productivity.return', { name: r.title })} onClick={() => mark(r, 'active')} />} />
      {form && (
        <FormSheet topic="tasks" title={t('productivity.form_title')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/productivity/task/{u}', { ...v, priority: Number(v.priority) })} fields={[
          [{ name: 'title', type: 'title', label: t('productivity.task_placeholder'), required: true }],
          [
            { name: 'due_date', type: 'date', label: t('action.due') },
            { name: 'priority', label: t('productivity.priority'), options: PRIORITIES.map(([value, key]) => [value, t(`productivity.priority_${key}`)]) },
          ],
        ]} />
      )}
    </>
  )
}
