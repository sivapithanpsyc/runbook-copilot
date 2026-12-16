import type { FormEvent } from 'react'
import { ArrowRight, Command, ShieldCheck } from 'lucide-react'

interface LoginPageProps {
  keyValue: string
  error: string
  setKey: (value: string) => void
  onSubmit: (event: FormEvent) => void
}

export function LoginPage({ keyValue, error, setKey, onSubmit }: LoginPageProps) {
  return <div className="login-shell">
    <div className="login-brand"><div className="brand-mark"><Command size={18} strokeWidth={2.5} /></div><span>runbook<span className="brand-light">copilot</span></span></div>
    <div className="login-left"><div className="login-content">
      <div className="eyebrow"><span className="eyebrow-dot" /> YOUR OPERATIONAL KNOWLEDGE, IN ONE PLACE</div>
      <h1>Keep your team<br />moving <em>forward.</em></h1>
      <p>Find the right answer in your runbooks, with the context and sources to act with confidence.</p>
      <div className="login-proof"><div className="proof-icon"><ShieldCheck size={20} /></div><span><b>Grounded in your documentation</b><small>Every answer is connected to a source your team can verify.</small></span></div>
      <div className="login-quote">“The right answer, right when you need it.”<span>RunbookCopilot</span></div>
    </div><div className="login-footer">© 2026 RunbookCopilot <span>·</span> Built for teams that keep things running</div></div>
    <div className="login-right"><div className="login-form-wrap">
      <div className="mobile-login-brand"><div className="brand-mark"><Command size={18} /></div><span>runbook<span className="brand-light">copilot</span></span></div>
      <div className="form-kicker">WELCOME BACK</div><h2>Sign in to your workspace</h2>
      <p className="form-intro">Use the API key provided by your workspace administrator.</p>
      <form onSubmit={onSubmit}><label htmlFor="api-key">Workspace API key</label>
        <input id="api-key" type="password" autoComplete="current-password" value={keyValue} onChange={event => setKey(event.target.value)} placeholder="Enter your API key" required />
        <small className="field-help">Keys are sent securely to your configured API service.</small>
        {error && <div className="login-error" role="alert">{error}</div>}
        <button className="sign-in-button" type="submit">Continue to workspace <ArrowRight size={16} /></button>
      </form>
      <div className="login-separator"><span /> <small>SECURE ACCESS</small> <span /></div>
      <div className="secure-note"><ShieldCheck size={15} /><span>Your key is stored in this browser and never sent anywhere but your API.</span></div>
      <div className="no-account">Need access? <span>Contact your workspace administrator</span></div>
    </div><div className="login-right-foot">Privacy <span>·</span> Terms <span>·</span> Help</div></div>
  </div>
}
