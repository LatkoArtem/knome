import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const MAX_MESSAGES = 100

/* What belongs to one account and is never kept in the browser */
const EMPTY = {
  data: null, // the records of two months, see records.js
  dataFailed: false,
  hidden: [], // records that are being deleted
  toast: null, // { id, name } of the last deleted record
  choices: {}, // the chosen segments of the pages
}

export const useStore = create(
  persist(
    (set) => ({
      userId: null,
      token: null, // never written to localStorage, see partialize
      userEmail: null,
      userName: null,
      messages: [],
      isConnected: false,
      isLoading: false,
      streamingContent: '',
      saveFailed: false,
      language: globalThis.navigator?.language?.startsWith('uk') ? 'ua' : 'en', // the first visit, then the saved choice
      isDemo: false, // the account of the demo button: invented data
      boot: 1, // the step at which the server of the browser demo is, see browser/worker.js
      answers: 0, // grows after every answer and every saved change, so the numbers are asked for again
      ...EMPTY,

      setAuth: ({ user_id, token, email = null, name, isDemo = false }) => set((s) => ({
        userId: user_id, token, userEmail: email, userName: name, isDemo,
        messages: s.userId === user_id ? s.messages : [], ...EMPTY,
      })),
      clearSession: () => set({ userId: null, token: null, userEmail: null, userName: null, messages: [], streamingContent: '', isLoading: false, ...EMPTY }),
      setMessages: (messages) => set({ messages }),
      addMessage: (msg) => set((s) => ({
        messages: [...s.messages, msg].slice(-MAX_MESSAGES),
      })),
      setConnected: (v) => set({ isConnected: v }),
      setLoading: (v) => set({ isLoading: v }),
      appendToStream: (token) => set((s) => ({ streamingContent: s.streamingContent + token, isLoading: false })),
      finalizeStream: () => set((s) => ({
        messages: s.streamingContent
          ? [...s.messages, { role: 'assistant', content: s.streamingContent, ts: Date.now() }].slice(-MAX_MESSAGES)
          : s.messages,
        streamingContent: '',
        isLoading: false,
        answers: s.answers + 1,
      })),
      setLanguage: (lang) => set({ language: lang }),
    }),
    {
      name: 'knome-store',
      partialize: (s) => ({
        userId: s.userId,
        userEmail: s.userEmail,
        userName: s.userName,
        messages: s.messages.slice(-MAX_MESSAGES),
        language: s.language,
        isDemo: s.isDemo,
      }),
    }
  )
)
