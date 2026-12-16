import { useState, type ReactNode } from 'react'
import { Sidebar, MobileBackdrop } from './Sidebar'
import { Topbar } from './Topbar'
import { HelpDialog } from './HelpDialog'
import { Alert } from '../ui/Alert'
import type { DocumentSummary } from '../../types/api'
import type { Page } from '../../types/app'

interface AppLayoutProps {
  children: ReactNode
  page: Page
  documents: DocumentSummary[]
  apiOnline: boolean
  error: string
  mobileNavOpen: boolean
  onNavigate: (page: Page) => void
  onSignOut: () => void
  onErrorDismiss: () => void
  onMobileNavChange: (open: boolean) => void
  onCheckConnection: () => void
}

export function AppLayout({ children, page, documents, apiOnline, error, mobileNavOpen, onNavigate, onSignOut, onErrorDismiss, onMobileNavChange, onCheckConnection }: AppLayoutProps) {
  const [helpOpen, setHelpOpen] = useState(false)
  return <div className="app-shell">
    <Sidebar page={page} documents={documents} open={mobileNavOpen} onNavigate={onNavigate} onSignOut={onSignOut} onClose={() => onMobileNavChange(false)} />
    {mobileNavOpen && <MobileBackdrop onClick={() => onMobileNavChange(false)} />}
    <main className="main-area"><Topbar page={page} apiOnline={apiOnline} onOpenMenu={() => onMobileNavChange(true)} onOpenHelp={() => setHelpOpen(true)} /><HelpDialog open={helpOpen} onClose={() => setHelpOpen(false)} onCheckConnection={onCheckConnection} />
      {error && <Alert message={error} onDismiss={onErrorDismiss} />}
      {children}
    </main>
  </div>
}
