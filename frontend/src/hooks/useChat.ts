import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { api, streamChat } from '../services/api'
import type { ChatMessage, ConversationSummary, StreamEvent } from '../types/api'

const ACTIVE_SESSION_KEY = 'runbookcopilot.activeSessionId'

export function useChat(setError: (error: string) => void, authenticated: boolean) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionIdState] = useState<string | undefined>(undefined)
  const sessionIdRef = useRef<string | undefined>(undefined)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [lastQuery, setLastQuery] = useState<Date>()
  const scrollRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  function setSessionId(value: string | undefined) {
    sessionIdRef.current = value
    setSessionIdState(value)
    if (value) localStorage.setItem(ACTIVE_SESSION_KEY, value)
    else localStorage.removeItem(ACTIVE_SESSION_KEY)
  }

  const refreshConversations = useCallback(async () => {
    try { setConversations(await api.listConversations()) }
    catch (error) { setError((error as Error).message) }
  }, [setError])

  useEffect(() => {
    if (!authenticated) return
    let cancelled = false
    setHistoryLoading(true)
    void api.listConversations().then(async items => {
      if (cancelled) return
      setConversations(items)
      const savedSession = localStorage.getItem(ACTIVE_SESSION_KEY)
      if (!savedSession) return
      try {
        const conversation = await api.getConversation(savedSession)
        if (cancelled) return
        setSessionId(savedSession)
        setMessages(conversation.messages.map(message => ({ ...message })))
      } catch {
        if (!cancelled) localStorage.removeItem(ACTIVE_SESSION_KEY)
      }
    }).catch(error => {
      if (!cancelled) setError((error as Error).message)
    }).finally(() => { if (!cancelled) setHistoryLoading(false) })
    return () => { cancelled = true }
  }, [authenticated, setError])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages])

  async function send(event?: FormEvent, documentIds?: string[]) {
    event?.preventDefault()
    const text = question.trim()
    if (!text || sending) return
    const controller = new AbortController()
    abortRef.current = controller
    setQuestion('')
    setSending(true)
    setError('')
    setLastQuery(new Date())
    setMessages(current => [...current, { role: 'user', content: text }, { role: 'assistant', content: '', citations: [], pending: true }])
    try {
      await streamChat(text, sessionIdRef.current, handleStreamEvent, controller.signal, documentIds)
      void refreshConversations()
    } catch (error) {
      finishAssistantMessage()
      setError((error as Error).message)
    } finally {
      setSending(false)
      abortRef.current = null
    }
  }

  function handleStreamEvent(event: StreamEvent) {
    if (event.type === 'token') {
      setMessages(current => current.map((message, index) => index === current.length - 1
        ? { ...message, content: message.content + event.text }
        : message))
    } else if (event.type === 'citation') {
      setMessages(current => current.map((message, index) => index === current.length - 1
        ? { ...message, citations: [...(message.citations || []), event.citation] }
        : message))
    } else {
      if (event.sessionId) setSessionId(event.sessionId)
      finishAssistantMessage()
    }
  }

  function finishAssistantMessage() {
    setMessages(current => current.map((message, index) => index === current.length - 1
      ? { ...message, pending: false }
      : message))
  }

  function onComposerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }

  function startNewConversation() {
    abortRef.current?.abort()
    setMessages([])
    setSessionId(undefined)
    setError('')
  }

  async function openConversation(id: string) {
    if (sending) return
    setHistoryLoading(true)
    setError('')
    try {
      const conversation = await api.getConversation(id)
      setSessionId(id)
      setMessages(conversation.messages.map(message => ({ ...message })))
    } catch (error) {
      setError((error as Error).message)
    } finally {
      setHistoryLoading(false)
    }
  }

  const clear = useCallback(() => {
    abortRef.current?.abort()
    setMessages([])
    setSessionId(undefined)
    setQuestion('')
    setSending(false)
  }, [])

  function markActivity() {
    setLastQuery(new Date())
  }

  return { messages, sessionId, question, setQuestion, sending, lastQuery, scrollRef, conversations, historyLoading, refreshConversations, openConversation, send, onComposerKey, startNewConversation, clear, markActivity }
}
