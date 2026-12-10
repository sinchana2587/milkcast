import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { clearAccessToken, getCookie, registerAuthListeners, setAccessToken } from '../services/api'
import { authService } from '../services/authService'

const AuthContext = createContext(null)

export function getRoleHomePath(role) {
  if (role === 'ADMIN') return '/admin'
  if (role === 'PROCUREMENT_MANAGER') return '/manager'
  return '/centre'
}

export function AuthProvider({ children, initialState = null }) {
  const navigate = useNavigate()
  const [user, setUser] = useState(initialState?.user ?? null)
  const [isLoading, setIsLoading] = useState(initialState ? false : true)
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState(false)

  useEffect(() => {
    registerAuthListeners({
      onTokenRefreshed: (data) => {
        if (data?.user) {
          setUser(data.user)
        }
      },
      onAuthFailure: (reason) => {
        clearAccessToken()
        setUser(null)
        if (reason === 'session_expired') {
          setSessionExpiredNotice(true)
          navigate('/login', { replace: true, state: { sessionExpired: true } })
        }
      },
      onPasswordChangeRequired: () => {
        setUser((prev) => (prev ? { ...prev, must_change_password: true } : prev))
        navigate('/change-password', { replace: true })
      },
    })
  }, [navigate])

  useEffect(() => {
    if (initialState) return
    let cancelled = false

    async function restoreSession() {
      if (!getCookie('mc_csrf')) {
        clearAccessToken()
        if (!cancelled) {
          setUser(null)
          setIsLoading(false)
        }
        return
      }
      try {
        const data = await authService.refresh()
        if (!cancelled && data?.user) {
          setAccessToken(data.access_token)
          setUser(data.user)
        }
      } catch {
        clearAccessToken()
        if (!cancelled) {
          setUser(null)
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false)
        }
      }
    }

    restoreSession()
    return () => {
      cancelled = true
    }
  }, [initialState])

  const login = useCallback(async (credentials) => {
    setSessionExpiredNotice(false)
    const data = await authService.login(credentials)
    setAccessToken(data.access_token)
    setUser(data.user)
    return data
  }, [])

  const logout = useCallback(async () => {
    try {
      await authService.logout()
    } catch {
      // Clear local auth state even if logout request fails
    } finally {
      clearAccessToken()
      setUser(null)
      setSessionExpiredNotice(false)
      navigate('/login', { replace: true })
    }
  }, [navigate])

  const refreshUser = useCallback(async () => {
    const me = await authService.getMe()
    setUser(me)
    return me
  }, [])

  const setUserFromTokenResponse = useCallback((tokenRes) => {
    if (tokenRes?.access_token) {
      setAccessToken(tokenRes.access_token)
    }
    if (tokenRes?.user) {
      setUser(tokenRes.user)
    }
  }, [])

  const updateUserLocal = useCallback((updater) => {
    setUser((prev) => (typeof updater === 'function' ? updater(prev) : updater))
  }, [])

  const clearSessionNotice = useCallback(() => {
    setSessionExpiredNotice(false)
  }, [])

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isLoading,
      sessionExpiredNotice,
      clearSessionNotice,
      login,
      logout,
      refreshUser,
      setUserFromTokenResponse,
      updateUserLocal,
    }),
    [
      user,
      isLoading,
      sessionExpiredNotice,
      clearSessionNotice,
      login,
      logout,
      refreshUser,
      setUserFromTokenResponse,
      updateUserLocal,
    ]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return ctx
}
