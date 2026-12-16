import { Activity, FileText, LoaderCircle, Plus, Search, ShieldCheck } from 'lucide-react'
import type { DragEvent } from 'react'
import { DocumentRow } from '../components/documents/DocumentRow'
import { UploadZone } from '../components/documents/UploadZone'
import type { DocumentSummary } from '../types/api'

interface KnowledgeBasePageProps {
  documents: DocumentSummary[]
  total: number
  filter: string
  loading: boolean
  uploading: boolean
  setFilter: (filter: string) => void
  onUpload: () => void
  onDrop: (event: DragEvent<HTMLDivElement>) => void
  onDelete: (document: DocumentSummary) => void
  onRefresh: () => void
}

export function KnowledgeBasePage({ documents, total, filter, loading, uploading, setFilter, onUpload, onDrop, onDelete, onRefresh }: KnowledgeBasePageProps) {
  return <div className="page-content">
    <div className="page-heading"><div><div className="greeting">YOUR TEAM’S SOURCE OF TRUTH</div><h1>Knowledge base</h1><p>Manage the runbooks your AI assistant uses to answer questions.</p></div><button className="primary-button" onClick={onUpload} disabled={uploading}><Plus size={16} /> {uploading ? 'Uploading…' : 'Upload document'}</button></div>
    <div className="kb-toolbar"><div className="kb-count"><b>{total}</b> {total === 1 ? 'document' : 'documents'} <span>·</span> Markdown files</div><div className="kb-actions"><div className="search-field"><Search size={15} /><input aria-label="Search documents" placeholder="Search documents..." value={filter} onChange={event => setFilter(event.target.value)} /><kbd>⌘ K</kbd></div><button className="icon-button" title="Refresh documents" onClick={onRefresh}><Activity size={16} /></button></div></div>
    <UploadZone uploading={uploading} onBrowse={onUpload} onDragOver={event => event.preventDefault()} onDrop={onDrop} />
    <div className="documents-table panel"><div className="table-heading"><span>DOCUMENT</span><span>STATUS</span><span>ACTIONS</span></div>
      {loading ? <div className="table-empty"><LoaderCircle className="spin" size={20} /> Loading documents…</div> : documents.length ? documents.map(document => <DocumentRow key={document.document_id} document={document} onDelete={() => onDelete(document)} />) : <div className="table-empty"><div className="empty-file"><FileText size={18} /></div><b>{filter ? 'No matching documents' : 'No documents yet'}</b><span>{filter ? 'Try another search.' : 'Upload a Markdown runbook to give your assistant its knowledge.'}</span>{!filter && <button className="secondary-button" onClick={onUpload}><Plus size={14} /> Upload your first document</button>}</div>}
    </div>
    <div className="kb-footnote"><ShieldCheck size={14} /> Documents are isolated by your authenticated workspace. Only admins can manage documents.</div>
  </div>
}
