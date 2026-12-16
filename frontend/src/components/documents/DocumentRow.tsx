import { FileText, Trash2 } from 'lucide-react'
import type { DocumentSummary } from '../../types/api'

export function DocumentRow({ document, compact = false, onDelete }: { document: DocumentSummary; compact?: boolean; onDelete?: () => void }) {
  return <div className={`document-row ${compact ? 'compact-row' : ''}`}>
    <div className="file-icon"><FileText size={17} /></div>
    <div className="doc-name"><b>{document.filename}</b><span>{document.chunks} indexed {document.chunks === 1 ? 'section' : 'sections'} <i>·</i> Markdown</span></div>
    <span className="status-badge"><i /> Indexed</span>
    {onDelete && <button className="icon-button delete-button" onClick={onDelete} aria-label={`Delete ${document.filename}`} title="Delete document"><Trash2 size={15} /></button>}
  </div>
}
