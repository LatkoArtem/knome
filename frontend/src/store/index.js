import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const MAX_MESSAGES = 100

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
      theme: 'dark',

      setAuth: ({ user_id, token, email = null, name }) => set((s) => ({
        userId: user_id, token, userEmail: email, userName: name,
        messages: s.userId === user_id ? s.messages : [],
      })),
      clearSession: () => set({ userId: null, token: null, userEmail: null, userName: null, messages: [], streamingContent: '', isLoading: false }),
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
      })),
      setLanguage: (lang) => set({ language: lang }),
      setTheme: (theme) => set({ theme }),
    }),
    {
      name: 'knome-store',
      partialize: (s) => ({
        userId: s.userId,
        userEmail: s.userEmail,
        userName: s.userName,
        messages: s.messages.slice(-MAX_MESSAGES),
        language: s.language,
        theme: s.theme,
      }),
    }
  )
)
