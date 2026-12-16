import { BookOpen, FileText, ShieldCheck, Sparkles } from 'lucide-react'
import type { ChatMessage } from '../../types/api'

export function KnowledgeContext({ messages }: { messages: ChatMessage[] }) {
  const sources = Array.from(new Set(messages.flatMap(message => message.citations || []).map(citation => citation.source)))
  return <aside className="assistant-side"><div className="side-card"><div className="side-card-title"><div className="side-card-icon"><BookOpen size={15} /></div><b>Knowledge context</b><span className="context-dot" /></div>
    <p>Your assistant searches these documents when you ask a question.</p><div className="context-metric"><b>{messages.length ? 'Active' : 'Ready'}</b><span>{messages.length ? 'Conversation in progress' : 'Waiting for your question'}</span></div>
    <div className="context-files"><span className="context-subhead">SOURCES CITED</span><div className="source-placeholder"><FileText size={15} /><span>{sources.length ? sources.join(', ') : 'Document names appear here when cited'}</span></div></div>
    <div className="side-card-note"><ShieldCheck size={14} /> Only your workspace’s documents are searched.</div>
  </div><div className="side-card tips-card"><div className="side-card-title"><div className="tips-icon"><Sparkles size={15} /></div><b>Tips for better answers</b></div><ul><li>Be specific about the service or task.</li><li>Ask one question at a time.</li><li>Check sources to verify each step.</li></ul></div><div className="assistant-status"><span className="status-pulse" /> Assistant ready <span>·</span> Powered by your runbooks</div></aside>
}
