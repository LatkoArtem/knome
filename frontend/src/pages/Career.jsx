import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Minus, Plus } from 'lucide-react'
import { shortDate } from '../format'
import { change, useAnswer } from '../records'
import PanelPage, { listOf } from '../components/Panels'
import { FormSheet } from '../components/Sheet'
import { Bar, Row, Rows } from '../components/ui'

const CATEGORIES = ['technical', 'soft', 'management', 'design', 'data', 'general']
const IMPACT = ['medium', 'low', 'high']

export default function Career() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null)
  const skills = useAnswer('/career/skills/{u}')
  const achievements = useAnswer('/career/achievements/{u}')
  const category = (key) => t(`career.cat_${key}`, key)
  const move = (skill, by) => change('PATCH', `/career/skill/${skill.id}/level`, { level: skill.level + by })

  const step = (skill, by) => {
    const Icon = by > 0 ? Plus : Minus
    return (
      <button type="button" disabled={by > 0 ? skill.level >= 10 : skill.level <= 1} onClick={() => move(skill, by)} aria-label={t(by > 0 ? 'action.more' : 'action.less', { name: skill.name })}
        className="btn w-10 px-0 text-topic hover:bg-press/60"><Icon className="w-4 h-4" strokeWidth={2.75} aria-hidden="true" /></button>
    )
  }

  return (
    <>
      <PanelPage topic="career" title={t('career.title')} sub={t('career.subtitle')} panels={[
        { key: 'skills', title: t('career.tab_skills'), add: () => setForm('skill'), empty: [t('career.skills_empty_title'), t('career.skills_empty_sub')],
          body: listOf(skills, skills?.skills, (rows) => (
            <Rows>
              {rows.map((skill) => (
                <Row key={skill.id} record={{ id: skill.id, name: skill.name }}
                  title={<><span className="flex items-baseline gap-2 mb-1.5"><span className="flex-1 min-w-0">{skill.name}</span><b className="font-semibold tabular-nums">{skill.level}</b><span className="text-sm text-dim">/ 10</span></span><Bar part={skill.level / 10} label={`${skill.name}: ${skill.level} / 10`} /></>}
                  sub={category(skill.category)} end={<span className="flex shrink-0 mr-3 rounded-full bg-fill">{step(skill, -1)}{step(skill, 1)}</span>} />
              ))}
            </Rows>
          )) },
        { key: 'achievements', title: t('career.tab_achievements'), add: () => setForm('achievement'), empty: [t('career.achievements_empty_title'), t('career.achievements_empty_sub')],
          body: listOf(achievements, achievements?.achievements, (rows) => (
            <Rows>
              {rows.map((a) => <Row key={a.id} record={{ id: a.id, name: a.title }} title={a.title} sub={[a.description, a.impact && t('career.impact', { level: t(`career.impact_${a.impact}`, a.impact) })].filter(Boolean).join('. ')} valueSub={shortDate(a.date)} />)}
            </Rows>
          )) },
      ]} />
      {form === 'skill' && (
        <FormSheet topic="career" title={t('career.new_skill')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/career/skill/{u}', v)} fields={[
          [{ name: 'name', type: 'title', label: t('career.skill_name_placeholder'), required: true }],
          [{ name: 'level', type: 'range', label: t('career.skill_level'), min: 1, max: 10, step: 1, value: 5, say: (v) => `${v} / 10` }, { name: 'category', label: t('action.category'), options: CATEGORIES.map((c) => [c, category(c)]) }],
        ]} />
      )}
      {form === 'achievement' && (
        <FormSheet topic="career" title={t('career.new_achievement')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/career/achievement/{u}', v)} fields={[
          [{ name: 'title', type: 'title', label: t('career.achievement_title_placeholder'), required: true }, { name: 'description', type: 'long', label: t('career.achievement_desc') }],
          [{ name: 'impact', label: t('career.impact_label'), options: IMPACT.map((key) => [key, t(`career.impact_${key}`)]) }],
        ]} />
      )}
    </>
  )
}
