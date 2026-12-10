import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { settingsService } from '../services/settingsService'
import { formatDate, formatDateTime, formatLitres } from '../utils/formatters'
import { useAuth } from './AuthContext'

const DEFAULT_SETTINGS = {
  date_format: 'DD MMM YYYY',
  volume_unit: 'L',
  timezone: 'UTC',
  warning_threshold_pct: 75,
  high_risk_threshold_pct: 90,
  over_capacity_threshold_pct: 100,
  capacity_basis: 'DAILY',
  capacity_snapshot_max_age_hours: 24,
  default_forecast_method: 'COMPARABLE_DAY_AVG',
  operator_backdate_days: 7,
}

const SettingsContext = createContext(null)

export function SettingsProvider({ children }) {
  const { isAuthenticated, user } = useAuth()
  const [settings, setSettings] = useState(DEFAULT_SETTINGS)
  const [loading, setLoading] = useState(false)

  const refreshSettings = useCallback(async () => {
    if (!isAuthenticated || user?.must_change_password) return null
    setLoading(true)
    try {
      const data = await settingsService.getSettings()
      if (data) {
        setSettings((prev) => ({ ...prev, ...data }))
      }
      return data
    } catch {
      return null
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated, user?.must_change_password])

  useEffect(() => {
    if (isAuthenticated && !user?.must_change_password) {
      refreshSettings()
    } else if (!isAuthenticated) {
      setSettings(DEFAULT_SETTINGS)
    }
  }, [isAuthenticated, user?.must_change_password, refreshSettings])

  const updateLocalSettings = useCallback((nextSettings) => {
    setSettings((prev) => ({ ...prev, ...nextSettings }))
  }, [])

  const fmtDate = useCallback(
    (iso) => formatDate(iso, settings.date_format, settings.timezone),
    [settings.date_format, settings.timezone]
  )

  const fmtDateTime = useCallback(
    (iso) => formatDateTime(iso, settings.date_format, settings.timezone),
    [settings.date_format, settings.timezone]
  )

  const fmtLitres = useCallback(
    (val, decimals) => formatLitres(val, settings.volume_unit || 'L', decimals),
    [settings.volume_unit]
  )

  const value = useMemo(
    () => ({
      settings,
      loading,
      refreshSettings,
      updateLocalSettings,
      fmtDate,
      fmtDateTime,
      fmtLitres,
    }),
    [settings, loading, refreshSettings, updateLocalSettings, fmtDate, fmtDateTime, fmtLitres]
  )

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}

export function useSettings() {
  const ctx = useContext(SettingsContext)
  if (!ctx) {
    throw new Error('useSettings must be used within a SettingsProvider')
  }
  return ctx
}
