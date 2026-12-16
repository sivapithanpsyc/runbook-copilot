import type { FormEvent, KeyboardEvent } from 'react'
import { LoaderCircle, Send, Sparkles } from 'lucide-react'

export function ChatComposer({ question, setQuestion, sending, onSubmit, onKey }: {
  question: string
  setQuestion: (question: string) => void
  sending: boolean
  onSubmit: (event?: FormEvent) => void
  onKey: (event: KeyboardEvent<HTMLTextAreaElement>) => void
}) {
  return <form className="composer-wrap" onSubmit={event => onSubmit(event)}><div className="composer">
    <textarea aria-label="Ask a question" placeholder="Ask anything about your runbooks..." value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={onKey} rows={1} disabled={sending} />
    <div className="composer-actions"><span><Sparkles size={13} /> Answers grounded in your documents</span><button type="submit" disabled={!question.trim() || sending} aria-label="Send question">{sending ? <LoaderCircle size={16} className="spin" /> : <Send size={16} />}</button></div>
  </div><div className="composer-foot"><span>AI can make mistakes. Check the cited source before taking action.</span><span><kbd>↵</kbd> to send <i>·</i> <kbd>⇧ ↵</kbd> for a new line</span></div></form>
}
