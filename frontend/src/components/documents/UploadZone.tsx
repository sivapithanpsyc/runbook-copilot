import { CloudUpload } from 'lucide-react'
import type { DragEvent } from 'react'

export function UploadZone({ uploading, onBrowse, onDragOver, onDrop }: {
  uploading: boolean
  onBrowse: () => void
  onDragOver: (event: DragEvent<HTMLDivElement>) => void
  onDrop: (event: DragEvent<HTMLDivElement>) => void
}) {
  return <div className="upload-zone" onDragOver={onDragOver} onDrop={onDrop}>
    <div className="upload-icon"><CloudUpload size={21} /></div>
    <div className="upload-copy"><b>{uploading ? 'Indexing your document…' : 'Add a runbook to your knowledge base'}</b><span>Drag and drop a Markdown file, or <button onClick={onBrowse}>browse files</button></span></div>
    <span className="upload-limit">.MD FILES <i /> SERVER CONFIGURED LIMIT</span>
  </div>
}
