import { useEffect, useRef, useCallback } from 'react'
import { useStore } from '../store'
import { openChatSocket, refreshToken } from '../api'

const RETRY_MS = 3000
const UNAUTHORIZED = 4401 // the access token has expired

export function useChat() {
  const ws = useRef(null)
  const userId = useStore((s) => s.userId)
  const addMessage = useStore((s) => s.addMessage)
  const setConnected = useStore((s) => s.setConnected)
  const setLoading = useStore((s) => s.setLoading)
  const appendToStream = useStore((s) => s.appendToStream)
  const finalizeStream = useStore((s) => s.finalizeStream)

  useEffect(() => {
    if (!userId) return
    let stopped = false
    let timer

    const connect = async () => {
      // Without a server refreshToken throws, and the socket below will not open either: try again later
      const token = useStore.getState().token ?? await refreshToken().catch(() => null)
      if (stopped) return
      if (!token) { timer = setTimeout(connect, RETRY_MS); return }

      let ready = false
      const socket = ws.current = openChatSocket(userId)
      socket.onopen = () => socket.send(JSON.stringify({ auth: token, lang: useStore.getState().language }))
      socket.onclose = ({ code }) => {
        if (stopped) return
        setConnected(false)
        finalizeStream()
        if (code === UNAUTHORIZED) useStore.setState({ token: null })
        timer = setTimeout(connect, ready ? 0 : RETRY_MS)
      }
      socket.onmessage = (e) => {
        const data = JSON.parse(e.data)
        if (data.ready) {
          ready = true
          setConnected(true)
        } else if (data.token !== undefined) {
          appendToStream(data.token)
        } else if (data.done) {
          finalizeStream()
        } else if (data.text) {
          // A message that Knome sends first
          addMessage({ role: 'assistant', content: data.text, ts: Date.now(), trigger_type: data.trigger_type ?? null })
          setLoading(false)
        }
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(timer)
      ws.current?.close()
      setConnected(false)
      setLoading(false)
    }
  }, [userId, addMessage, setConnected, setLoading, appendToStream, finalizeStream])

  const send = useCallback((text) => {
    addMessage({ role: 'user', content: text, ts: Date.now() })
    setLoading(true)
    ws.current.send(JSON.stringify({ text, lang: useStore.getState().language }))
  }, [addMessage, setLoading])

  return { send }
}
