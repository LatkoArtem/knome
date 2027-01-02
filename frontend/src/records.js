/* What the interface shows from the server, and every change of it */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, sendChange } from './api'
import { useStore } from './store'

/* The records of two months: the main screen and the pages with charts count from them */
export async function loadRecords() {
  const { userId } = useStore.getState()
  const res = await api(`/records/${userId}`).catch(() => null)
  const data = res?.ok ? await res.json() : null
  if (userId === useStore.getState().userId) useStore.setState(data ? { data, dataFailed: false } : { dataFailed: true })
}

const without = (hidden, value) => (Array.isArray(value) ? value.filter((row) => !hidden.includes(row?.id)) : value)

/* The records without those that are being deleted. They are asked for again after every answer and every change */
export function useData() {
  const { data, dataFailed, hidden, answers, userId } = useStore()
  useEffect(() => { if (userId) loadRecords() }, [answers, userId])
  return useMemo(() => ({
    failed: dataFailed && !data,
    data: data && {
      ...data,
      tasks: without(hidden, data.tasks),
      records: Object.fromEntries(Object.entries(data.records).map(([type, rows]) => [type, without(hidden, rows)])),
    },
  }), [data, dataFailed, hidden])
}

/* One answer of the server for a page. Null while it is loading, `false` when it has not come */
export function useAnswer(path) {
  const { userId, answers, hidden } = useStore()
  const [answer, setAnswer] = useState(null)
  useEffect(() => {
    let old = false
    if (path) {
      api(path.replace('{u}', userId)).then((res) => (res.ok ? res.json() : false)).catch(() => false)
        .then((result) => { if (!old) setAnswer((before) => result || before || false) })
    }
    return () => { old = true }
  }, [path, userId, answers])
  return useMemo(() => {
    if (!answer) return answer
    return Array.isArray(answer) ? without(hidden, answer)
      : Object.fromEntries(Object.entries(answer).map(([key, value]) => [key, without(hidden, value)]))
  }, [answer, hidden])
}

/* Saves a change and asks for the numbers again. False means that nothing was saved: the form must stay open */
export async function change(method, path, body) {
  const ok = await sendChange(method, path.replace('{u}', useStore.getState().userId), body)
  if (ok) useStore.setState((s) => ({ answers: s.answers + 1 }))
  return ok
}

/* A deleted record disappears at once and is deleted on the server a little later, so that it can be returned */
const UNDO_MS = 7000
const waiting = new Map()
const show = (id) => useStore.setState((s) => ({ hidden: s.hidden.filter((other) => other !== id), toast: s.toast?.id === id ? null : s.toast }))

async function finish(id) {
  clearTimeout(waiting.get(id))
  waiting.delete(id)
  useStore.setState((s) => ({ toast: s.toast?.id === id ? null : s.toast }))
  if (!await change('DELETE', `/record/${id}`)) show(id)
}

export function remove(id, name) {
  waiting.set(id, setTimeout(finish, UNDO_MS, id))
  useStore.setState((s) => ({ hidden: [...s.hidden, id], toast: { id, name } }))
}
export function undo(id) {
  clearTimeout(waiting.get(id))
  waiting.delete(id)
  show(id)
}
export const finishAll = () => Promise.all([...waiting.keys()].map(finish))
globalThis.addEventListener?.('pagehide', finishAll)

/* Remembers a choice of a page, such as Week or Month, until the tab is closed */
export function useChoice(key, first) {
  const value = useStore((s) => s.choices[key]) ?? first
  const set = useCallback((next) => useStore.setState((s) => ({ choices: { ...s.choices, [key]: next } })), [key])
  return [value, set]
}
