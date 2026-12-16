import { X } from 'lucide-react'

export function Alert({ message, onDismiss }: { message: string; onDismiss: () => void }) {
  return <div className="alert" role="alert"><span>{message}</span><button onClick={onDismiss} aria-label="Dismiss error"><X size={15} /></button></div>
}
