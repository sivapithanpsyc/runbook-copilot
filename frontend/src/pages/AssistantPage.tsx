import { useRef } from 'react'
import type { FormEvent, KeyboardEvent, RefObject } from 'react'
import { Plus } from 'lucide-react'
import { ChatComposer } from '../components/chat/ChatComposer'
import { ChatWelcome, MessageList } from '../components/chat/MessageList'
import { KnowledgeContext } from '../components/chat/KnowledgeContext'
import type { ChatMessage } from '../types/api'

interface AssistantPageProps {
  messages: ChatMessage[]
  question: string
  sending: boolean
  scrollRef: RefObject<HTMLDivElement | null>
  setQuestion: (question: string) => void
  onSubmit: (event?: FormEvent) => void
  onKey: (event: KeyboardEvent<HTMLTextAreaElement>) => void
  onSource: (source: string) => void
  onNew: () => void
}

export function AssistantPage({ messages, question, sending, scrollRef, setQuestion, onSubmit, onKey, onSource, onNew }: AssistantPageProps) {
  const composerRef = useRef<HTMLFormElement>(null)
  function submitSuggestion(suggestion: string) {
    setQuestion(suggestion)
    window.setTimeout(() => composerRef.current?.requestSubmit(), 20)
  }
  return <div className="assistant-layout"><div className="assistant-main">
    <div className="assistant-header"><div><div className="greeting">YOUR DOCUMENTATION, ANSWERED</div><h1>AI assistant</h1><p>Ask a question and get a grounded answer from your runbooks.</p></div><button className="secondary-button new-chat" onClick={onNew}><Plus size={14} /> New conversation</button></div>
    <div className="chat-scroll" ref={scrollRef}>{messages.length ? <MessageList messages={messages} onSource={onSource} /> : <ChatWelcome onSuggestion={submitSuggestion} />}</div>
    <div ref={node => { if (node) composerRef.current = node.querySelector('form') || null }}><ChatComposer question={question} setQuestion={setQuestion} sending={sending} onSubmit={onSubmit} onKey={onKey} /></div>
  </div><KnowledgeContext messages={messages} /></div>
}
