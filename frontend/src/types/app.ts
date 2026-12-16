import type { Activity, BookOpen, LayoutDashboard, MessageSquareText, Settings } from 'lucide-react'

export type Page = 'Overview' | 'Knowledge base' | 'AI assistant' | 'Analytics' | 'Settings'
export type NavigationIcon = typeof LayoutDashboard | typeof BookOpen | typeof MessageSquareText | typeof Activity | typeof Settings
export interface NavigationItem {
  label: Page
  icon: NavigationIcon
}
