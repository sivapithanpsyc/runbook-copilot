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
export interface AuthUser { id: string; full_name: string; email: string; tenant_id: string; role: 'admin' | 'member'; must_change_password: boolean }
const storedSession = (() => { try { return JSON.parse(localStorage.getItem('runbookcopilot.session') || 'null') as { token: string; expiresAt: number; user: AuthUser } | null } catch { return null } })()
let accessToken = storedSession && storedSession.expiresAt > Date.now() ? storedSession.token : ''
let currentUser = accessToken ? storedSession?.user || null : null

export const auth = {
  get token() { return accessToken },
  get user() { return currentUser },
  setToken(value: string, expiresAt: number, user: AuthUser | null = null) {
    accessToken = value
    currentUser = value ? user : null
    if (value) localStorage.setItem('runbookcopilot.session', JSON.stringify({ token: value, expiresAt, user }))
    else localStorage.removeItem('runbookcopilot.session')
  },
  async signIn(email: string, password: string) { return authRequest('/auth/signin', { email, password }) },
  async signUp(fullName: string, email: string, password: string) { return authRequest('/auth/signup', { full_name: fullName, email, password }) },
  async createMember(fullName: string, email: string, password: string) { return request<{ id: string; email: string; role: 'member' }>('/auth/members', { method: 'POST', body: JSON.stringify({ full_name: fullName, email, password }) }) },
  async changePassword(currentPassword: string, newPassword: string) { return request<{ status: string }>('/auth/change-password', { method: 'POST', body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }) },
}

export interface AuthResponse { access_token: string; token_type: 'bearer'; expires_at: string; user: AuthUser }
async function authRequest(path: string, body: object): Promise<AuthResponse> {
  const headers = withNgrokHeader(new Headers({ 'Content-Type': 'application/json' }))
  const response = await fetch(`${baseUrl}${path}`, { method: 'POST', headers, body: JSON.stringify(body) })
  const result = await response.json() as AuthResponse & { detail?: string }
  if (!response.ok) throw new ApiError(result.detail || `Request failed (${response.status})`, response.status)
  auth.setToken(result.access_token, Date.parse(result.expires_at), result.user)
  return result
}

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers =  withNgrokHeader(new Headers(init.headers))
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`${baseUrl}${path}`, { ...init, headers })
  } catch {
    throw new ApiError('Could not reach the API. Check the server and VITE_API_BASE_URL.', 0)
  }

  if (!response.ok) {
    if (response.status === 401) {
      auth.setToken('', 0)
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
  documentIds?: string[],
) {
  const headers = withNgrokHeader(new Headers({ 'Content-Type': 'application/json', Accept: 'text/event-stream' }))
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  let response: Response
  try {
    response = await fetch(`${baseUrl}/chat/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ question, ...(sessionId ? { session_id: sessionId } : {}), document_ids: documentIds?.length ? documentIds : undefined }),
      signal,
    })
  } catch {
    if (signal.aborted) return
    throw new ApiError('Could not reach the API. Check the server and VITE_API_BASE_URL.', 0)
  }

  if (!response.ok) {
    if (response.status === 401) {
      auth.setToken('', 0)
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
