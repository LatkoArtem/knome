import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { dayName, shortDate } from '../format'
import { addDays, isoDay } from '../dates'
import { change, remove, useAnswer } from '../records'
import Sheet, { FormSheet } from '../components/Sheet'
import { AddButton, Editable, Empty, Failed, Page, Row, Rows, Section, Skeleton } from '../components/ui'

const TYPES = ['friend', 'family', 'colleague', 'mentor']
const TALKS = ['call', 'message', 'meeting', 'general']

/* The first letters instead of a photo */
const Face = ({ name }) => (
  <span aria-hidden="true" className="shrink-0 w-10 h-10 rounded-full bg-topic-soft text-topic font-bold flex items-center justify-center">{name.trim()[0]?.toUpperCase()}</span>
)

/* A person: what is known about them and when you last talked */
function Contact({ contact, onClose }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const talks = useAnswer(`/relationships/interactions/{u}/${contact.id}?limit=5`)
  const about = [[t('relationships.form_birthday'), shortDate(contact.birthday, { day: 'numeric', month: 'long' })], [t('relationships.form_notes'), contact.notes]].filter(([, value]) => value)
  return (
    <Sheet topic="contacts" title={contact.name} onClose={onClose}>
      {(close) => (
        <div className="space-y-5">
          <div className="card rows overflow-hidden">
            <Row title={t('relationships.type')} value={<span className="font-normal">{t(`relationships.type_${contact.relationship_type}`, contact.relationship_type)}</span>} />
            {about.map(([label, value]) => <Row key={label} title={<span className="flex gap-4"><span className="shrink-0">{label}</span><span className="flex-1 min-w-0 text-right text-dim">{value}</span></span>} />)}
          </div>
          <Editable title={t('relationships.talks')} action={<button type="button" onClick={() => setForm(true)} className="btn-text">{t('ui.add')}</button>}>
            {talks?.interactions?.length ? (
              <Rows>
                {talks.interactions.map((talk) => (
                  <Row key={talk.id} record={{ id: talk.id, name: talk.note }} title={talk.note} sub={t([`relationships.interaction_type_${talk.interaction_type}`, 'relationships.interaction_type_other'])} valueSub={dayName(talk.date)} />
                ))}
              </Rows>
            ) : <p className="card px-4 py-4 text-dim">{t(talks === false ? 'today.failed' : talks ? 'relationships.interactions_empty' : 'ui.loading')}</p>}
          </Editable>
          <button type="button" onClick={() => { close(); remove(contact.id, contact.name) }} className="card row justify-center font-semibold text-bad">{t('relationships.delete')}</button>
          {form && (
            <FormSheet topic="contacts" title={t('relationships.new_talk')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/relationships/interaction/{u}', { ...v, contact_id: contact.id })} fields={[
              [{ name: 'note', type: 'title', label: t('relationships.interaction_placeholder'), required: true }],
              [{ name: 'interaction_type', label: t('relationships.how'), options: TALKS.map((key) => [key, t([`relationships.interaction_type_${key}`, 'relationships.interaction_type_other'])]) }],
            ]} />
          )}
        </div>
      )}
    </Sheet>
  )
}

export default function Relationships() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const [open, setOpen] = useState(null)
  const answer = useAnswer('/relationships/contacts/{u}')
  const contacts = answer?.contacts ?? []
  const soon = contacts.filter((c) => c.days_until_birthday !== null && c.days_until_birthday <= 30).sort((a, b) => a.days_until_birthday - b.days_until_birthday)

  return (
    <Page topic="contacts" title={t('relationships.title')} sub={t('relationships.subtitle')} action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>}
      aside={soon.length > 0 && (
        <Section title={t('relationships.birthdays_title')}>
          <Rows>
            {soon.map((c) => (
              <Row key={c.id} title={c.name} sub={shortDate(addDays(isoDay(), c.days_until_birthday), { day: 'numeric', month: 'long' })}
                value={<span className="text-topic">{c.days_until_birthday ? t('time.in_days', { n: c.days_until_birthday }) : t('time.today')}</span>} />
            ))}
          </Rows>
        </Section>
      )}>
      {answer === null ? <Skeleton heights={[240]} /> : answer === false ? <Failed onAgain={() => window.location.reload()} /> : contacts.length ? (
        <Section title={t('relationships.contacts_title')} className="order-3">
          <Rows>
            {contacts.map((c) => <Row key={c.id} lead={<Face name={c.name} />} title={c.name} onClick={() => setOpen(c)} sub={[t(`relationships.type_${c.relationship_type}`, c.relationship_type), c.notes].filter(Boolean).join(', ')} />)}
          </Rows>
        </Section>
      ) : <Empty topic="contacts" title={t('relationships.contacts_empty_title')}>{t('relationships.contacts_empty_sub')}</Empty>}
      {open && <Contact contact={open} onClose={() => setOpen(null)} />}
      {form && (
        <FormSheet topic="contacts" title={t('relationships.new_contact')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/relationships/contact/{u}', v)} fields={[
          [{ name: 'name', type: 'title', label: t('relationships.form_name_placeholder'), required: true }],
          [
            { name: 'relationship_type', label: t('relationships.type'), options: TYPES.map((key) => [key, t(`relationships.type_${key}`)]) },
            { name: 'birthday', type: 'date', label: t('relationships.form_birthday') },
          ],
          [{ name: 'notes', type: 'long', rows: 2, label: t('relationships.form_notes') }],
        ]} />
      )}
    </Page>
  )
}
