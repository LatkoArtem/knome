import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { changes } from '../changes'
import { useStore } from '../store'

export function useToday() {
  const userId = useStore((s) => s.userId)
  const answers = useStore((s) => s.answers)
  const [state, setState] = useState({ data: null, changed: {}, version: 0, failed: false })
  const last = useRef(null)

  const load = useCallback(async () => {
    const res = await api(`/today/${userId}`).catch(() => null)
    if (!res?.ok) { setState((s) => ({ ...s, failed: true })); return }
    const data = await res.json()
    const changed = last.current ? changes(last.current, data) : {}
    last.current = data
    setState((s) => ({ data, changed, version: s.version + 1, failed: false }))
  }, [userId])

  useEffect(() => { load() }, [load, answers])
  return { ...state, reload: load }
}
