export interface DocumentSummary {
  document_id: string
  filename: string
  chunks: number
}

export interface UploadResponse {
  document_id: string
  chunks: number
}

export interface DeleteResponse {
  document_id: string
  points_removed: number
}

export interface Citation {
  document_id: string
  source: string
  chunk_id: string
  header_path: string
}

export type StreamEvent =
  | { type: 'token'; text: string }
  | { type: 'citation'; citation: Citation }
  | { type: 'done'; requestId?: string; sessionId?: string }

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  pending?: boolean
}
