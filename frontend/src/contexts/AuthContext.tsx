import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { apiRequest, setCsrfToken } from '@/api/client'
import type { UserProfile } from '@/types/api'

interface AuthContextValue {
  user: UserProfile | null
  isLoading: boolean
  refreshUser: () => Promise<UserProfile | null>
  setAuthenticatedUser: (user: UserProfile, csrfToken?: string) => void
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const refreshUser = useCallback(async (): Promise<UserProfile | null> => {
    try {
      const me = await apiRequest<UserProfile>('/auth/me')
      setUser(me)
      return me
    } catch {
      setUser(null)
      return null
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshUser()
  }, [refreshUser])

  const setAuthenticatedUser = useCallback((nextUser: UserProfile, csrfToken?: string) => {
    if (csrfToken) {
      setCsrfToken(csrfToken)
    }
    setUser(nextUser)
    setIsLoading(false)
  }, [])

  const logout = useCallback(async () => {
    try {
      await apiRequest('/auth/logout', { method: 'POST' })
    } finally {
      setCsrfToken(null)
      setUser(null)
    }
  }, [])

  return (
    <AuthContext.Provider value={{ user, isLoading, refreshUser, setAuthenticatedUser, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
