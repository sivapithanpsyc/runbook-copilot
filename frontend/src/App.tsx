import { useEffect, useRef, useState, type DragEvent } from 'react'
import { AppLayout } from './components/layout/AppLayout'
import { AssistantPage } from './pages/AssistantPage'
import { AnalyticsPage } from './pages/AnalyticsPage'
import { KnowledgeBasePage } from './pages/KnowledgeBasePage'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { SettingsPage } from './pages/SettingsPage'
import { ChangePasswordPage } from './pages/ChangePasswordPage'
import { useAuth } from './hooks/useAuth'
import { useChat } from './hooks/useChat'
import { useDocuments } from './hooks/useDocuments'
import type { Page } from './types/app'
import type { DocumentSummary } from './types/api'

export default function App() {
  const authState = useAuth()
  const documentsState = useDocuments(authState.setError)
  const chatState = useChat(authState.setError, authState.authenticated)
  const [page, setPage] = useState<Page>('Overview')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (authState.authenticated) void documentsState.refresh()
  }, [authState.authenticated, documentsState.refresh])

  useEffect(() => {
    const clearConversation = () => chatState.clear()
    window.addEventListener('auth-expired', clearConversation)
    return () => window.removeEventListener('auth-expired', clearConversation)
  }, [chatState.clear])

  function signOut() {
    chatState.clear()
    documentsState.clear()
    authState.signOut()
    setPage('Overview')
  }

  async function upload(files: FileList | File[]) {
    await documentsState.upload(files, message => {
      window.dispatchEvent(new CustomEvent('toast', { detail: message }))
      setPage('Knowledge base')
      chatState.markActivity()
    })
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  function onUploaded(message: string) {
    window.dispatchEvent(new CustomEvent('toast', { detail: message }))
    setPage('Knowledge base')
    chatState.markActivity()
  }

  function uploadFromDrop(event: DragEvent<HTMLDivElement>) {
    documentsState.onDrop(event, onUploaded)
  }

  if (!authState.authenticated) {
    return <LoginPage onSubmit={authState.signIn} error={authState.error} />
  }

  if (authState.mustChangePassword) {
    return <ChangePasswordPage error={authState.error} onSubmit={authState.changePassword} />
  }

  return <AppLayout
    page={page}
    documents={documentsState.documents}
    apiOnline={documentsState.apiOnline}
    error={authState.error}
    mobileNavOpen={mobileNavOpen}
    onNavigate={nextPage => { setPage(nextPage); authState.setError('') }}
    onSignOut={signOut}
    onErrorDismiss={() => authState.setError('')}
    onMobileNavChange={setMobileNavOpen}
    onCheckConnection={() => void documentsState.refresh()}
  >
    {page === 'Overview' && <OverviewPage documents={documentsState.documents} lastQuery={chatState.lastQuery} loading={documentsState.loading} onUpload={() => fileInputRef.current?.click()} onNavigate={setPage} />}
    {page === 'Knowledge base' && <KnowledgeBasePage documents={documentsState.filteredDocuments} total={documentsState.documents.length} filter={documentsState.filter} loading={documentsState.loading} uploading={documentsState.uploading} setFilter={documentsState.setFilter} onUpload={() => fileInputRef.current?.click()} onDrop={uploadFromDrop} onDelete={(document: DocumentSummary) => void documentsState.remove(document)} onRefresh={() => void documentsState.refresh()} />}
    {page === 'AI assistant' && <AssistantPage messages={chatState.messages} question={chatState.question} sending={chatState.sending} scrollRef={chatState.scrollRef} conversations={chatState.conversations} historyLoading={chatState.historyLoading} activeSessionId={chatState.sessionId} documents={documentsState.documents} setQuestion={chatState.setQuestion} onSubmit={chatState.send} onKey={chatState.onComposerKey} onSource={source => { documentsState.setFilter(source); setPage('Knowledge base') }} onNew={chatState.startNewConversation} onOpenConversation={chatState.openConversation} />}
    {page === 'Analytics' && <AnalyticsPage />}
    {page === 'Settings' && <SettingsPage onSignOut={signOut} canManageMembers={authState.user?.role === 'admin'} />}
    <input ref={fileInputRef} className="sr-only" type="file" accept=".md,text/markdown" onChange={event => event.target.files && void upload(event.target.files)} aria-label="Choose a Markdown document" />
  </AppLayout>
}
