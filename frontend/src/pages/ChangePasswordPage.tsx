import { useState, type FormEvent } from 'react'
import { ArrowRight, Command, ShieldCheck } from 'lucide-react'

export function ChangePasswordPage({ error, onSubmit }: { error: string; onSubmit: (current: string, next: string) => Promise<void> }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [validation, setValidation] = useState('')
  function submit(event: FormEvent) {
    event.preventDefault()
    if (next !== confirm) { setValidation('The new passwords do not match.'); return }
    setValidation('')
    void onSubmit(current, next)
  }
  return <div className="login-shell">
    <div className="login-left"><div className="login-content"><div className="eyebrow"><span className="eyebrow-dot" /> ACCOUNT SECURITY</div><h1>One quick<br />step to <em>begin.</em></h1><p>Your administrator created your account with a temporary password. Choose a private password to continue to your workspace.</p><div className="login-proof"><div className="proof-icon"><ShieldCheck size={20} /></div><span><b>Keep your password private</b><small>Only you should know your new password.</small></span></div></div></div>
    <div className="login-right"><div className="login-form-wrap"><div className="mobile-login-brand"><div className="brand-mark"><Command size={18} /></div><span>runbook<span className="brand-light">copilot</span></span></div><div className="form-kicker">PASSWORD UPDATE REQUIRED</div><h2>Choose a new password</h2><p className="form-intro">Use at least 8 characters. Your temporary password will stop working after this change.</p>
      <form onSubmit={submit}><label htmlFor="current-password">Temporary password</label><input id="current-password" type="password" value={current} onChange={event => setCurrent(event.target.value)} autoComplete="current-password" required maxLength={72} />
        <label htmlFor="new-password">New password</label><input id="new-password" type="password" value={next} onChange={event => setNext(event.target.value)} autoComplete="new-password" required minLength={8} maxLength={72} />
        <label htmlFor="confirm-password">Confirm new password</label><input id="confirm-password" type="password" value={confirm} onChange={event => setConfirm(event.target.value)} autoComplete="new-password" required minLength={8} maxLength={72} />
        {(error || validation) && <div className="login-error" role="alert">{error || validation}</div>}
        <button className="sign-in-button" type="submit">Save password and continue <ArrowRight size={16} /></button>
      </form>
    </div></div>
  </div>
}
