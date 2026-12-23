import { useState, type FormEvent } from 'react'
import { ArrowRight, Command, ShieldCheck } from 'lucide-react'

interface LoginPageProps {
  error: string
  onSubmit: (event: FormEvent, mode: 'signin' | 'signup', fullName: string, email: string, password: string) => Promise<void>
}

export function LoginPage({ error, onSubmit }: LoginPageProps) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signup = mode === 'signup'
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
      <div className="form-kicker">{signup ? 'CREATE YOUR WORKSPACE' : 'WELCOME BACK'}</div><h2>{signup ? 'Create your account' : 'Sign in to your workspace'}</h2>
      <p className="form-intro">{signup ? 'Start a private workspace for your team’s runbooks.' : 'Enter your email and password to continue.'}</p>
      <form onSubmit={(event) => { event.preventDefault(); void onSubmit(event, mode, fullName, email, password) }}>
        {signup && <><label htmlFor="full-name">Full name</label><input id="full-name" autoComplete="name" value={fullName} onChange={event => setFullName(event.target.value)} placeholder="Your name" required maxLength={255} /></>}
        <label htmlFor="email">Email</label><input id="email" type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} placeholder="you@company.com" required />
        <label htmlFor="password">Password</label><input id="password" type="password" autoComplete={signup ? 'new-password' : 'current-password'} value={password} onChange={event => setPassword(event.target.value)} placeholder={signup ? '8–72 characters' : 'Enter your password'} required minLength={signup ? 8 : 1} maxLength={72} />
        {error && <div className="login-error" role="alert">{error}</div>}
        <button className="sign-in-button" type="submit">{signup ? 'Create account' : 'Continue to workspace'} <ArrowRight size={16} /></button>
      </form>
      <div className="login-separator"><span /> <small>SECURE ACCESS</small> <span /></div>
      <div className="secure-note"><ShieldCheck size={15} /><span>Your password is stored securely and never shared with the browser.</span></div>
      <div className="no-account">{signup ? 'Already have an account?' : 'New to RunbookCopilot?'} <button type="button" className="auth-switch" onClick={() => { setMode(signup ? 'signin' : 'signup'); }}>{signup ? 'Sign in' : 'Create an account'}</button></div>
    </div><div className="login-right-foot">Privacy <span>·</span> Terms <span>·</span> Help</div></div>
  </div>
}
