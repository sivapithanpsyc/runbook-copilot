import { useState, type FormEvent } from 'react'
import { CircleHelp, Command, LogOut, Settings, ShieldCheck, Users } from 'lucide-react'
import { ApiError, auth } from '../services/api'

export function SettingsPage({ onSignOut, canManageMembers }: { onSignOut: () => void; canManageMembers: boolean }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [memberMessage, setMemberMessage] = useState('')
  const [memberError, setMemberError] = useState('')
  const [saving, setSaving] = useState(false)

  async function addMember(event: FormEvent) {
    event.preventDefault(); setMemberError(''); setMemberMessage(''); setSaving(true)
    try {
      await auth.createMember(name, email, password)
      setMemberMessage(`Member account created for ${email}. Share the temporary password with them securely.`)
      setName(''); setEmail(''); setPassword('')
    } catch (cause) { setMemberError(cause instanceof ApiError ? cause.message : 'Could not create the member account.') }
    finally { setSaving(false) }
  }

  return <div className="page-content"><div className="page-heading"><div><div className="greeting">MANAGE YOUR WORKSPACE</div><h1>Settings</h1><p>Workspace and account settings for your RunbookCopilot access.</p></div></div>
    <div className="settings-grid"><section className="panel settings-card"><div className="settings-card-head"><div className="settings-heading-icon"><Users size={17} /></div><div><h3>Workspace access</h3><p>Identity and permissions come from your signed-in account.</p></div></div>
      <div className="setting-row"><div><b>Workspace</b><span>Resolved from your account on the server</span></div><span className="readonly-value">Server managed <ShieldCheck size={13} /></span></div>
      <div className="setting-row"><div><b>Role</b><span>Enforced by backend permissions</span></div><span className="role-badge">{canManageMembers ? 'Admin' : 'Member'}</span></div>
      <div className="setting-row"><div><b>Team members</b><span>{canManageMembers ? 'Create member accounts for this workspace' : 'Ask a workspace admin to add teammates'}</span></div></div>
      {canManageMembers && <form className="member-create-form" onSubmit={event => void addMember(event)}><h4>Add a member</h4><p>They will join this workspace as a member and must replace the temporary password at first sign-in.</p>
        <label htmlFor="member-name">Full name</label><input id="member-name" value={name} onChange={event => setName(event.target.value)} autoComplete="name" required maxLength={255} />
        <label htmlFor="member-email">Email</label><input id="member-email" type="email" value={email} onChange={event => setEmail(event.target.value)} autoComplete="email" required />
        <label htmlFor="member-password">Temporary password</label><input id="member-password" type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="new-password" required minLength={8} maxLength={72} />
        {memberError && <div className="login-error" role="alert">{memberError}</div>}{memberMessage && <div className="member-success" role="status">{memberMessage}</div>}
        <button className="sign-in-button" type="submit" disabled={saving}>{saving ? 'Creating account…' : 'Create member account'}</button>
      </form>}
      <div className="settings-note"><CircleHelp size={14} /> Members can chat and view documents. Admins can upload and delete documents.</div>
    </section><section className="panel settings-card"><div className="settings-card-head"><div className="settings-heading-icon violet"><Settings size={17} /></div><div><h3>Account</h3><p>Manage your local access to this workspace.</p></div></div>
      <div className="account-card"><div className="user-avatar large">U</div><div><b>Signed-in account</b><span>{canManageMembers ? 'Workspace administrator' : 'Workspace member'}</span></div><span className="session-live"><i /> Active</span></div>
      <button className="signout-button" onClick={onSignOut}><LogOut size={15} /> Sign out of this browser</button>
      <div className="settings-note"><ShieldCheck size={14} /> The access token is stored in this browser and sent only to the configured API.</div>
    </section></div>
    <div className="api-config panel"><div className="api-config-icon"><Command size={16} /></div><div><b>API connection</b><span>Configure <code>VITE_API_BASE_URL</code> in <code>frontend/.env</code> to change your backend URL.</span></div><span className="config-chip">CONFIGURATION</span></div>
  </div>
}
