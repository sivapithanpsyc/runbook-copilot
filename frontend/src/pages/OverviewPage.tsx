import { Activity, ArrowRight, ArrowUpRight, BookOpen, ChevronDown, CircleHelp, Clock3, FileText, Gauge, MessageSquareText, MoreHorizontal, Plus, ShieldCheck, Sparkles, Zap, type LucideIcon } from 'lucide-react'
import { DocumentRow } from '../components/documents/DocumentRow'
import type { DocumentSummary } from '../types/api'
import type { Page } from '../types/app'

interface OverviewPageProps {
  documents: DocumentSummary[]
  lastQuery?: Date
  loading: boolean
  onUpload: () => void
  onNavigate: (page: Page) => void
}

export function OverviewPage({ documents, lastQuery, loading, onUpload, onNavigate }: OverviewPageProps) {
  const chunks = documents.reduce((sum, document) => sum + document.chunks, 0)
  return <div className="page-content">
    <div className="page-heading"><div><div className="greeting">{new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date()).toUpperCase()}</div><h1>Welcome back <span className="wave">✳</span></h1><p>Here’s what’s happening across your knowledge workspace.</p></div><button className="primary-button" onClick={onUpload}><Plus size={16} /> Add documents</button></div>
    <div className="welcome-banner"><div className="banner-content"><span className="banner-pill"><Sparkles size={12} /> YOUR AI KNOWLEDGE ASSISTANT</span><h2>Good answers start with<br />good documentation.</h2><p>Ask across your runbooks and find the steps you need without digging through folders.</p><button className="banner-button" onClick={() => onNavigate('AI assistant')}>Ask your assistant <ArrowRight size={15} /></button></div><BannerVisual /></div>
    <div className="section-heading"><div><h2>Workspace overview</h2><p>A quick look at your knowledge base and activity.</p></div><span className="range-pill">Last 30 days <ChevronDown size={13} /></span></div>
    <div className="stats-grid"><StatCard icon={FileText} label="Documents indexed" value={loading ? '—' : `${documents.length}`} hint={`${chunks} indexed sections`} accent="purple" /><StatCard icon={MessageSquareText} label="Questions asked" value="—" hint="Usage tracking not enabled" accent="blue" /><StatCard icon={Clock3} label="Last activity" value={lastQuery ? timeAgo(lastQuery) : '—'} hint={lastQuery ? 'Latest workspace action' : 'No recent activity'} accent="green" /><StatCard icon={Gauge} label="Assistant status" value="Ready" hint="Connected to your runbooks" accent="orange" /></div>
    <div className="overview-bottom"><section className="panel recent-panel"><div className="panel-heading"><div><h3>Recent documents</h3><p>Your latest indexed runbooks</p></div><button className="text-action" onClick={() => onNavigate('Knowledge base')}>View all <ArrowUpRight size={14} /></button></div>{documents.length ? documents.slice(0, 4).map(document => <DocumentRow key={document.document_id} document={document} compact />) : <div className="empty-compact"><div className="empty-file"><FileText size={18} /></div><div><b>{loading ? 'Loading your documents…' : 'Your knowledge base is ready'}</b><span>{loading ? 'Connecting to your workspace' : 'Add a Markdown runbook to get started.'}</span></div><button onClick={onUpload} aria-label="Upload a document"><span>＋</span></button></div>}</section>
      <section className="panel activity-panel"><div className="panel-heading"><div><h3>Recent activity</h3><p>What’s happening in your workspace</p></div><MoreHorizontal size={17} className="muted-icon" /></div><div className="activity-empty"><div className="activity-icon"><Activity size={17} /></div><div><b>No recent activity yet</b><span>Queries and document updates will show up here.</span></div></div><div className="activity-note"><Zap size={14} /><span>Usage tracking isn’t part of the current API.</span></div></section>
    </div><div className="page-foot">RunbookCopilot <span>·</span> Your knowledge, ready when you need it <span className="foot-right">Need help? <CircleHelp size={13} /></span></div>
  </div>
}

function StatCard({ icon: Icon, label, value, hint, accent }: { icon: LucideIcon; label: string; value: string; hint: string; accent: string }) {
  return <div className="stat-card"><div className={`stat-icon ${accent}`}><Icon size={16} /></div><span className="stat-label">{label}</span><div className="stat-value">{value}</div><div className="stat-hint">{hint}</div></div>
}

function BannerVisual() {
  return <div className="banner-visual"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="orbit-core"><Sparkles size={27} /></div><div className="orbit-chip chip-a"><BookOpen size={14} /> Runbooks</div><div className="orbit-chip chip-b"><MessageSquareText size={14} /> Answers</div><div className="orbit-chip chip-c"><ShieldCheck size={14} /> Sources</div></div>
}

function timeAgo(date: Date) {
  const minutes = Math.max(1, Math.floor((Date.now() - date.getTime()) / 60000))
  return minutes < 60 ? `${minutes} min ago` : `${Math.floor(minutes / 60)} hr ago`
}
