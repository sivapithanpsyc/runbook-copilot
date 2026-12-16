import { Activity, BookOpen, ChevronDown, Command, LayoutDashboard, LogOut, MessageSquareText, Settings, X, type LucideIcon } from 'lucide-react'
import type { NavigationItem, Page } from '../../types/app'
import type { DocumentSummary } from '../../types/api'

const navigation: NavigationItem[] = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Knowledge base', icon: BookOpen },
  { label: 'AI assistant', icon: MessageSquareText },
  { label: 'Analytics', icon: Activity },
  { label: 'Settings', icon: Settings },
]

interface SidebarProps {
  page: Page
  documents: DocumentSummary[]
  open: boolean
  onNavigate: (page: Page) => void
  onSignOut: () => void
  onClose: () => void
}

export function Sidebar({ page, documents, open, onNavigate, onSignOut, onClose }: SidebarProps) {
  return <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
    <div className="brand"><div className="brand-mark"><Command size={18} strokeWidth={2.5} /></div><span>runbook<span className="brand-light">copilot</span></span><button className="mobile-close icon-button" onClick={onClose} aria-label="Close navigation"><X size={17} /></button></div>
    <button className="workspace-switch"><div className="workspace-avatar">W</div><span className="workspace-copy"><b>Your workspace</b><small>Workspace</small></span><ChevronDown size={15} /></button>
    <div className="sidebar-label">WORKSPACE</div>
    <nav aria-label="Main navigation">{navigation.map(item => {
      const Icon = item.icon as LucideIcon
      return <button key={item.label} onClick={() => { onNavigate(item.label); onClose() }} className={`nav-item ${page === item.label ? 'nav-active' : ''}`}>
        <Icon size={17} strokeWidth={1.8} /><span>{item.label}</span>{item.label === 'Knowledge base' && <span className="nav-count">{documents.length}</span>}
      </button>
    })}</nav>
    <div className="sidebar-spacer" />
    <button className="user-profile" onClick={onSignOut}><div className="user-avatar">U</div><span className="user-copy"><b>Workspace member</b><small>Authenticated user</small></span><LogOut size={15} className="logout-icon" /></button>
  </aside>
}

export function MobileBackdrop({ onClick }: { onClick: () => void }) {
  return <button aria-label="Close menu overlay" className="mobile-backdrop" onClick={onClick} />
}
