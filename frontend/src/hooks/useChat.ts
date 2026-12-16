import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { streamChat } from '../services/api'
import type { ChatMessage, StreamEvent } from '../types/api'

export function useChat(setError: (error: string) => void) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string>()
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [lastQuery, setLastQuery] = useState<Date>()
  const scrollRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages])

  async function send(event?: FormEvent) {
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
      await streamChat(text, sessionId, handleStreamEvent, controller.signal)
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

  return { messages, question, setQuestion, sending, lastQuery, scrollRef, send, onComposerKey, startNewConversation, clear, markActivity }
}
