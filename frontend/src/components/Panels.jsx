import { useTranslation } from 'react-i18next'
import { useChoice } from '../records'
import { AddButton, Editable, Empty, Failed, Page, Section, Segmented, Skeleton } from './ui'

/* The body of a panel: null while the answer of the server is on its way, false when it has not come, undefined when there are no rows */
export const listOf = (answer, rows, render) => (answer ? (rows?.length ? render(rows) : undefined) : answer)

/* A page with several lists: segments on a phone, columns next to each other on a wide screen.
   panels: { key, title, add, addText, empty: [title, sub], body } */
export default function PanelPage({ topic, title, sub, top, panels }) {
  const { t } = useTranslation()
  const [key, setKey] = useChoice(topic, panels[0].key)
  const chosen = panels.find((panel) => panel.key === key)
  const columns = panels.length === 3 ? 'xl:grid-cols-3' : 'xl:grid-cols-2'

  return (
    <Page topic={topic} title={title} sub={sub} action={chosen.add && <span className="xl:hidden"><AddButton onClick={chosen.add}>{chosen.addText ?? t('ui.add')}</AddButton></span>}>
      {top}
      <Segmented label={title} options={panels.map((panel) => [panel.key, panel.title])} value={key} onChange={setKey} className="xl:hidden sm:max-w-md" />
      <div className={`grid gap-6 items-start max-xl:!mt-2 ${columns}`}>
        {panels.map((panel) => (
          <Editable key={panel.key} title={<span className="max-xl:sr-only">{panel.title}</span>} className={`min-w-0 ${panel.key === key ? '' : 'max-xl:hidden'}`}
            action={panel.add && <button type="button" onClick={panel.add} aria-label={`${t('ui.add')}: ${panel.title}`} className="btn-text max-xl:hidden">{t('ui.add')}</button>}>
            {panel.body === null ? <Skeleton heights={[180]} /> : panel.body === false ? <Failed onAgain={() => window.location.reload()} /> : panel.body === undefined ? <Empty topic={topic} title={panel.empty[0]}>{panel.empty[1]}</Empty> : <div className="space-y-4">{panel.body}</div>}
          </Editable>
        ))}
      </div>
    </Page>
  )
}

/* The last, quieter list of a page: what is done, bought or finished */
export const Later = ({ title, children, action }) => <Section title={<span className="text-lg text-dim font-semibold">{title}</span>} action={action}>{children}</Section>
