import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, auth } from '../services/api'

export function useAuth() {
  const [authenticated, setAuthenticated] = useState(Boolean(auth.token))
  const [mustChangePassword, setMustChangePassword] = useState(Boolean(auth.user?.must_change_password))
  const [error, setError] = useState('')

  useEffect(() => {
    const expired = () => { setAuthenticated(false); setMustChangePassword(false); setError('Your session expired. Please sign in again.') }
    window.addEventListener('auth-expired', expired)
    return () => window.removeEventListener('auth-expired', expired)
  }, [])

  async function signIn(event: FormEvent, mode: 'signin' | 'signup', fullName: string, email: string, password: string) {
    event.preventDefault(); setError('')
    try {
      const result = mode === 'signup' ? await auth.signUp(fullName, email, password) : await auth.signIn(email, password)
      setMustChangePassword(result.user.must_change_password)
      setAuthenticated(true)
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Could not reach the API. Please try again.') }
  }
  async function changePassword(currentPassword: string, newPassword: string) {
    setError('')
    try {
      await auth.changePassword(currentPassword, newPassword)
      const result = await auth.signIn(auth.user?.email || '', newPassword)
      setMustChangePassword(result.user.must_change_password)
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Could not update the password. Please try again.') }
  }
  function signOut() { auth.setToken('', 0); setAuthenticated(false); setMustChangePassword(false) }
  return { authenticated, mustChangePassword, user: auth.user, error, setError, signIn, changePassword, signOut }
}
