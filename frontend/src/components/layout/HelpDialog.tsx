import { ArrowRight, CircleHelp, X } from 'lucide-react'

export function HelpDialog({ open, onClose, onCheckConnection }: { open: boolean; onClose: () => void; onCheckConnection: () => void }) {
  return open && <div className="dialog-backdrop" onClick={onClose}><div className="dialog" role="dialog" aria-modal="true" aria-label="Help" onClick={event => event.stopPropagation()}>
      <button className="dialog-close icon-button" onClick={onClose} aria-label="Close"><X size={16} /></button>
      <div className="dialog-icon"><CircleHelp size={20} /></div><h3>Need a hand?</h3>
      <p>RunbookCopilot connects to your FastAPI service. Check the API connection indicator or review the backend contract in the project README.</p>
      <button className="primary-button" onClick={() => { onClose(); onCheckConnection() }}>Check connection <ArrowRight size={15} /></button>
    </div></div>
}
