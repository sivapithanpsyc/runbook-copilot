import type { 
  Citation, 
  ConversationResponse, 
  ConversationSummary, 
  DeleteResponse, 
  DocumentSummary, 
  StreamEvent, 
  UploadResponse 
} from '../types/api'

const baseUrl = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
function withNgrokHeader(headers: Headers): Headers {
  if (/ngrok-free\.(dev|app)|ngrok\.io/i.test(baseUrl)) {
    headers.set('ngrok-skip-browser-warning', 'true')
  }
  return headers
}
let apiKey = localStorage.getItem('runbookcopilot.apiKey') || ''

export const auth = {
  get key() { return apiKey },
  setKey(value: string) {
    apiKey = value.trim()
    if (apiKey) localStorage.setItem('runbookcopilot.apiKey', apiKey)
    else localStorage.removeItem('runbookcopilot.apiKey')
  },
}

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers =  withNgrokHeader(new Headers(init.headers))
  if (apiKey) headers.set('X-API-Key', apiKey)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`${baseUrl}${path}`, { ...init, headers })
  } catch {
    throw new ApiError('Could not reach the API. Check the server and VITE_API_BASE_URL.', 0)
  }

  if (!response.ok) {
    if (response.status === 401) {
      auth.setKey('')
      window.dispatchEvent(new Event('auth-expired'))
    }
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json() as { detail?: string }
      message = body.detail || message
    } catch { /* Keep the status message. */ }
    throw new ApiError(message, response.status)
  }
  return response.json() as Promise<T>
}

export const api = {
  health: () => request<{ status: string; service: string }>('/health'),
  listDocuments: () => request<DocumentSummary[]>('/documents'),
  uploadDocument: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<UploadResponse>('/documents', { method: 'POST', body })
  },
  deleteDocument: (id: string) => request<DeleteResponse>(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  chat: (question: string) => request<{ answer: string }>('/chat', { method: 'POST', body: JSON.stringify({ question }) }),
  listConversations: () => request<ConversationSummary[]>('/chat/sessions'),
  getConversation: (id: string) => request<ConversationResponse>(`/chat/sessions/${encodeURIComponent(id)}`),
}

export async function streamChat(
  question: string,
  sessionId: string | undefined,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
) {
  const headers = withNgrokHeader(new Headers({ 'Content-Type': 'application/json', Accept: 'text/event-stream' }))
  if (apiKey) headers.set('X-API-Key', apiKey)
  let response: Response
  try {
    response = await fetch(`${baseUrl}/chat/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ question, ...(sessionId ? { session_id: sessionId } : {}) }),
      signal,
    })
  } catch {
    if (signal.aborted) return
    throw new ApiError('Could not reach the API. Check the server and VITE_API_BASE_URL.', 0)
  }

  if (!response.ok) {
    if (response.status === 401) {
      auth.setKey('')
      window.dispatchEvent(new Event('auth-expired'))
    }
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json() as { detail?: string }
      message = body.detail || message
    } catch { /* Keep the status message. */ }
    throw new ApiError(message, response.status)
  }
  if (!response.body) throw new ApiError('Streaming is not available in this browser.', response.status)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let boundary: number
    while ((boundary = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      let name = ''
      let data = ''
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith('event:')) name = line.slice(6).trim()
        if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!data) continue
      const payload = JSON.parse(data) as Record<string, string>
      if (name === 'token') onEvent({ type: 'token', text: payload.text || '' })
      else if (name === 'citation') onEvent({ type: 'citation', citation: payload as unknown as Citation })
      else if (name === 'done') onEvent({ type: 'done', requestId: payload.request_id, sessionId: payload.session_id })
      else if (name === 'error') throw new ApiError(payload.message || 'The assistant could not complete the response.', 500)
    }
  }
}
