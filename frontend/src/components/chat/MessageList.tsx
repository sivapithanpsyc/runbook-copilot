import { ArrowUpRight, BookOpen, Sparkles } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ChatMessage } from '../../types/api'

export function MessageList({ messages, onSource }: { messages: ChatMessage[]; onSource: (source: string) => void }) {
  if (!messages.length) return null
  return <div className="message-list">{messages.map((message, index) => <div className={`message message-${message.role}`} key={`${index}-${message.role}`}>
    <div className={`message-avatar ${message.role}`}>{message.role === 'user' ? 'U' : <Sparkles size={15} />}</div>
    <div className="message-body"><span className="message-author">{message.role === 'user' ? 'You' : 'RunbookCopilot'} <i>·</i> {message.role === 'user' ? 'just now' : 'assistant'}</span>
      {message.role === 'assistant' ? <div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>{message.pending && !message.content && <div className="typing"><i /><i /><i /></div>}</div> : <p>{message.content}</p>}
      {!!message.citations?.length && <div className="citations"><span className="citation-label">SOURCES</span>{message.citations.map(citation => <button className="citation-chip" key={citation.chunk_id} title={`${citation.header_path} · Open in knowledge base`} onClick={() => onSource(citation.source)}><BookOpen size={13} /><span>{citation.source}</span><small>{citation.chunk_id}</small></button>)}</div>}
    </div>
  </div>)}</div>
}

export function ChatWelcome({ onSuggestion }: { onSuggestion: (question: string) => void }) {
  const suggestions = ['How do I roll back a deployment?', 'What’s our incident response process?', 'Summarize the on-call handoff steps']
  return <div className="chat-welcome"><div className="assistant-orb"><Sparkles size={25} /></div><span className="welcome-overline">RUNBOOKCOPILOT ASSISTANT</span><h2>What can I help you<br />figure out today?</h2><p>I’ll search your team’s documentation and show you where the answer came from.</p><div className="suggestions">{suggestions.map(suggestion => <button key={suggestion} onClick={() => onSuggestion(suggestion)}>{suggestion}<ArrowUpRight size={14} /></button>)}</div></div>
}
