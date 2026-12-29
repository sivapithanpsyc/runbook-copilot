import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Check, ChevronDown, FileText, LoaderCircle, Send, Sparkles } from 'lucide-react'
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
  const [open, setOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const scopeLabel =
    selectedDocumentIds.length === 0
      ? 'All docs'
      : selectedDocumentIds.length === 1
        ? documents.find(d => d.document_id === selectedDocumentIds[0])?.filename ?? '1 doc selected'
        : `${selectedDocumentIds.length} docs selected`

  return <form className="composer-wrap" onSubmit={event => onSubmit(event)}><div className="composer">
    {documents.length > 0 && onToggleDocument && (
      <div ref={dropdownRef} style={{ position: 'relative', display: 'inline-block', marginBottom: '6px' }}>
        <button
          type="button"
          onClick={() => setOpen(prev => !prev)}
          disabled={sending}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            fontSize: '12px',
            fontWeight: 500,
            padding: '4px 10px',
            borderRadius: '8px',
            border: selectedDocumentIds.length > 0 ? '1px solid #6366f1' : '1px solid #e2e8f0',
            background: selectedDocumentIds.length > 0 ? '#eef2ff' : '#f8fafc',
            color: selectedDocumentIds.length > 0 ? '#4f46e5' : '#475569',
            cursor: 'pointer',
          }}
        >
          <FileText size={13} />
          <span>Scope: {scopeLabel}</span>
          <ChevronDown size={13} style={{ opacity: 0.7 }} />
        </button>

        {open && (
          <div
            style={{
              position: 'absolute',
              bottom: 'calc(100% + 6px)',
              left: 0,
              minWidth: '260px',
              maxWidth: '340px',
              maxHeight: '240px',
              overflowY: 'auto',
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '10px',
              boxShadow: '0 10px 25px -5px rgba(15, 23, 42, 0.12), 0 4px 10px -4px rgba(15, 23, 42, 0.08)',
              padding: '6px',
              zIndex: 50,
            }}
          >
            <button
              type="button"
              onClick={() => {
                onClearDocuments?.()
                setOpen(false)
              }}
              style={{
                width: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '8px',
                padding: '6px 8px',
                borderRadius: '6px',
                border: 'none',
                background: selectedDocumentIds.length === 0 ? '#eef2ff' : 'transparent',
                color: selectedDocumentIds.length === 0 ? '#4f46e5' : '#0f172a',
                fontSize: '12px',
                fontWeight: selectedDocumentIds.length === 0 ? 600 : 500,
                cursor: 'pointer',
                textAlign: 'left',
              }}
            >
              <span>All docs</span>
              {selectedDocumentIds.length === 0 && <Check size={13} />}
            </button>

            <div style={{ height: '1px', background: '#f1f5f9', margin: '4px 0' }} />

            {documents.map(doc => {
              const active = selectedDocumentIds.includes(doc.document_id)
              return (
                <button
                  key={doc.document_id}
                  type="button"
                  onClick={() => onToggleDocument(doc.document_id)}
                  style={{
                    width: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '8px',
                    padding: '6px 8px',
                    borderRadius: '6px',
                    border: 'none',
                    background: active ? '#eef2ff' : 'transparent',
                    color: active ? '#4f46e5' : '#334155',
                    fontSize: '12px',
                    fontWeight: active ? 600 : 400,
                    cursor: 'pointer',
                    textAlign: 'left',
                  }}
                >
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {doc.filename}
                  </span>
                  {active && <Check size={13} style={{ flexShrink: 0 }} />}
                </button>
              )
            })}
          </div>
        )}
      </div>
    )}
    <textarea aria-label="Ask a question" placeholder="Ask anything about your runbooks..." value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={onKey} rows={1} disabled={sending} />
    <div className="composer-actions"><span><Sparkles size={13} /> Answers grounded in your documents</span><button type="submit" disabled={!question.trim() || sending} aria-label="Send question">{sending ? <LoaderCircle size={16} className="spin" /> : <Send size={16} />}</button></div>
  </div><div className="composer-foot"><span>AI can make mistakes. Check the cited source before taking action.</span><span><kbd>↵</kbd> to send <i>·</i> <kbd>⇧ ↵</kbd> for a new line</span></div></form>
}
