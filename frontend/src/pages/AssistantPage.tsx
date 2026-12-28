import { useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent, RefObject } from 'react'
import { Clock3, LoaderCircle, Plus } from 'lucide-react'
import { ChatComposer } from '../components/chat/ChatComposer'
import { ChatWelcome, MessageList } from '../components/chat/MessageList'
import type { ChatMessage, ConversationSummary, DocumentSummary } from '../types/api'

interface AssistantPageProps {
  messages: ChatMessage[]
  question: string
  sending: boolean
  conversations: ConversationSummary[]
  historyLoading: boolean
  activeSessionId?: string
  documents?: DocumentSummary[]
  scrollRef: RefObject<HTMLDivElement | null>
  setQuestion: (question: string) => void
  onSubmit: (event?: FormEvent, documentIds?: string[]) => void
  onKey: (event: KeyboardEvent<HTMLTextAreaElement>) => void
  onSource: (source: string) => void
  onNew: () => void
  onOpenConversation: (id: string) => void
}

export function AssistantPage({ messages, question, sending, scrollRef, conversations, historyLoading, activeSessionId, documents = [], setQuestion, onSubmit, onSource, onNew, onOpenConversation }: AssistantPageProps) {
  const composerRef = useRef<HTMLFormElement>(null)
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([])
  const activeIds = selectedDocumentIds.filter(id => documents.some(d => d.document_id === id))

  function toggleDocument(id: string) {
    setSelectedDocumentIds(current =>
      current.includes(id) ? current.filter(item => item !== id) : [...current, id]
    )
  }

  function submitSuggestion(suggestion: string) {
    setQuestion(suggestion)
    window.setTimeout(() => composerRef.current?.requestSubmit(), 20)
  }

  function handleKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      composerRef.current?.requestSubmit()
    }
  }
  return <div className="assistant-layout"><aside className="conversation-history"><div className="history-heading"><Clock3 size={15} /><b>Conversations</b></div>{historyLoading && !conversations.length ? <div className="history-empty"><LoaderCircle size={14} className="spin" /> Loading history…</div> : conversations.length ? <div className="history-list">{conversations.map(conversation => <button key={conversation.session_id} className={`history-item ${activeSessionId === conversation.session_id ? 'history-item-active' : ''}`} title={conversation.title} onClick={() => onOpenConversation(conversation.session_id)} disabled={sending}><span>{conversation.title}</span><small>{new Date(conversation.updated_at).toLocaleDateString()}</small></button>)}</div> : <div className="history-empty">Your conversations will appear here.</div>}</aside><div className="assistant-main">
    <div className="assistant-header"><div><div className="greeting">YOUR DOCUMENTATION, ANSWERED</div><h1>AI assistant</h1><p>Ask a question and get a grounded answer from your runbooks.</p></div><button className="secondary-button new-chat" onClick={onNew}><Plus size={14} /> New conversation</button></div>
    <div className="chat-scroll" ref={scrollRef}>{messages.length ? <MessageList messages={messages} onSource={onSource} /> : <ChatWelcome onSuggestion={submitSuggestion} />}</div>
    <div ref={node => { if (node) composerRef.current = node.querySelector('form') || null }}><ChatComposer question={question} setQuestion={setQuestion} sending={sending} onSubmit={event => onSubmit(event, activeIds)} onKey={handleKey} documents={documents} selectedDocumentIds={activeIds} onToggleDocument={toggleDocument} onClearDocuments={() => setSelectedDocumentIds([])} /></div>
  </div></div>
}
