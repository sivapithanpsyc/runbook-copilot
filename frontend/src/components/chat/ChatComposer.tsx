import type { FormEvent, KeyboardEvent } from 'react'
import { FileText, LoaderCircle, Send, Sparkles } from 'lucide-react'
import type { DocumentSummary } from '../../types/api'

export function ChatComposer({
  question,
  setQuestion,
  sending,
  onSubmit,
  onKey,
  documents = [],
  selectedDocumentIds = [],
  onToggleDocument,
  onClearDocuments,
}: {
  question: string
  setQuestion: (question: string) => void
  sending: boolean
  onSubmit: (event?: FormEvent) => void
  onKey: (event: KeyboardEvent<HTMLTextAreaElement>) => void
  documents?: DocumentSummary[]
  selectedDocumentIds?: string[]
  onToggleDocument?: (id: string) => void
  onClearDocuments?: () => void
}) {
  return <form className="composer-wrap" onSubmit={event => onSubmit(event)}><div className="composer">
    {documents.length > 0 && onToggleDocument && (
      <div className="composer-docs" style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', padding: '0 0 8px 0', alignItems: 'center' }}>
        <span style={{ fontSize: '12px', opacity: 0.7, display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
          <FileText size={12} /> Scope:
        </span>
        <button
          type="button"
          onClick={onClearDocuments}
          disabled={sending}
          style={{
            fontSize: '12px',
            padding: '2px 8px',
            borderRadius: '999px',
            border: '1px solid currentColor',
            opacity: selectedDocumentIds.length === 0 ? 1 : 0.6,
            fontWeight: selectedDocumentIds.length === 0 ? 600 : 400,
            cursor: 'pointer',
          }}
        >
          All docs
        </button>
        {documents.map(doc => {
          const active = selectedDocumentIds.includes(doc.document_id)
          return (
            <button
              key={doc.document_id}
              type="button"
              onClick={() => onToggleDocument(doc.document_id)}
              disabled={sending}
              style={{
                fontSize: '12px',
                padding: '2px 8px',
                borderRadius: '999px',
                border: '1px solid currentColor',
                opacity: active ? 1 : 0.6,
                fontWeight: active ? 600 : 400,
                cursor: 'pointer',
              }}
            >
              {doc.filename}
            </button>
          )
        })}
      </div>
    )}
    <textarea aria-label="Ask a question" placeholder="Ask anything about your runbooks..." value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={onKey} rows={1} disabled={sending} />
    <div className="composer-actions"><span><Sparkles size={13} /> Answers grounded in your documents</span><button type="submit" disabled={!question.trim() || sending} aria-label="Send question">{sending ? <LoaderCircle size={16} className="spin" /> : <Send size={16} />}</button></div>
  </div><div className="composer-foot"><span>AI can make mistakes. Check the cited source before taking action.</span><span><kbd>↵</kbd> to send <i>·</i> <kbd>⇧ ↵</kbd> for a new line</span></div></form>
}
