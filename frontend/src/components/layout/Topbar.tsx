import { CircleHelp, Menu } from 'lucide-react'
import type { Page } from '../../types/app'

interface TopbarProps {
  page: Page
  apiOnline: boolean
  onOpenMenu: () => void
  onOpenHelp: () => void
}

export function Topbar({ page, apiOnline, onOpenMenu, onOpenHelp }: TopbarProps) {
  return <header className="topbar">
    <button className="mobile-menu icon-button" onClick={onOpenMenu} aria-label="Open navigation"><Menu size={18} /></button>
    <div className="breadcrumbs">Your workspace <span>/</span> <b>{page}</b></div>
    <div className="topbar-actions"><span className={`api-status ${apiOnline ? 'online' : ''}`}><i />{apiOnline ? 'All systems operational' : 'API disconnected'}</span><button className="help-button" aria-label="Help" onClick={onOpenHelp}><CircleHelp size={17} /></button><div className="mini-avatar">U</div></div>
  </header>
}
