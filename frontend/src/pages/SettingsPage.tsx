import { CircleHelp, Command, LogOut, Settings, ShieldCheck, Users } from 'lucide-react'

export function SettingsPage({ onSignOut }: { onSignOut: () => void }) {
  return <div className="page-content"><div className="page-heading"><div><div className="greeting">MANAGE YOUR WORKSPACE</div><h1>Settings</h1><p>Workspace and account settings for your RunbookCopilot access.</p></div></div>
    <div className="settings-grid"><section className="panel settings-card"><div className="settings-card-head"><div className="settings-heading-icon"><Users size={17} /></div><div><h3>Workspace access</h3><p>Identity and permissions come from your API key.</p></div></div>
      <div className="setting-row"><div><b>Workspace</b><span>Resolved by the API key on the server</span></div><span className="readonly-value">Server managed <ShieldCheck size={13} /></span></div>
      <div className="setting-row"><div><b>Role</b><span>Enforced by backend permissions</span></div><span className="role-badge">Role details unavailable</span></div>
      <div className="setting-row"><div><b>Team members</b><span>Manage members and roles</span></div><span className="unavailable-badge">Not supported</span></div>
      <div className="settings-note"><CircleHelp size={14} /> Team and workspace administration endpoints aren’t available in this API.</div>
    </section><section className="panel settings-card"><div className="settings-card-head"><div className="settings-heading-icon violet"><Settings size={17} /></div><div><h3>Account</h3><p>Manage your local access to this workspace.</p></div></div>
      <div className="account-card"><div className="user-avatar large">U</div><div><b>Workspace session</b><span>Authenticated with an API key</span></div><span className="session-live"><i /> Active</span></div>
      <button className="signout-button" onClick={onSignOut}><LogOut size={15} /> Sign out of this browser</button>
      <div className="settings-note"><ShieldCheck size={14} /> The API key is stored in browser local storage and sent only to the configured API.</div>
    </section></div>
    <div className="api-config panel"><div className="api-config-icon"><Command size={16} /></div><div><b>API connection</b><span>Configure <code>VITE_API_BASE_URL</code> in <code>frontend/.env</code> to change your backend URL.</span></div><span className="config-chip">CONFIGURATION</span></div>
  </div>
}
