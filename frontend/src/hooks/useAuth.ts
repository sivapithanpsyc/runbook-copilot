import { useEffect, useState, type FormEvent } from 'react'
import { auth } from '../services/api'

export function useAuth() {
  const [key, setKey] = useState(auth.key)
  const [authenticated, setAuthenticated] = useState(Boolean(auth.key))
  const [error, setError] = useState('')

  useEffect(() => {
    const expired = () => {
      setAuthenticated(false)
      setError('Your API key was rejected. Sign in with an active key.')
    }
    window.addEventListener('auth-expired', expired)
    return () => window.removeEventListener('auth-expired', expired)
  }, [])

  function signIn(event: FormEvent) {
    event.preventDefault()
    if (!key.trim()) return
    auth.setKey(key)
    setAuthenticated(true)
    setError('')
  }

  function signOut() {
    auth.setKey('')
    setAuthenticated(false)
    setKey('')
  }

  return { key, setKey, authenticated, error, setError, signIn, signOut }
}
