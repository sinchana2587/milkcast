import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Save } from 'lucide-react'
import {
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  FormField,
  Input,
  PageHeader,
  PageLoader,
  Select,
  Textarea,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { settingsService } from '../../services/settingsService'
import { applyServerFieldErrors, extractApiError } from '../../utils/errors'

const COMMON_TIMEZONES = [
  'UTC',
  'Asia/Kolkata',
  'Asia/Colombo',
  'Asia/Kathmandu',
  'Africa/Nairobi',
  'Europe/London',
  'America/New_York',
  'America/Chicago',
  'Australia/Sydney',
]

export function SettingsPage() {
  const { updateUserLocal } = useAuth()
  const { updateLocalSettings } = useSettings()
  const toast = useToast()

  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [saveError, setSaveError] = useState(null)
  const [orgCode, setOrgCode] = useState('')

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm()

  const loadSettings = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const s = await settingsService.getSettings()
      setOrgCode(s.organization?.code || '')
      reset({
        organization_name: s.organization?.name || '',
        contact_email: s.organization?.contact_email || '',
        contact_phone: s.organization?.contact_phone || '',
        address: s.organization?.address || '',
        timezone: s.timezone || 'UTC',
        date_format: s.date_format || 'DD MMM YYYY',
        volume_unit: s.volume_unit || 'L',
        warning_threshold_pct: s.warning_threshold_pct ?? 75,
        high_risk_threshold_pct: s.high_risk_threshold_pct ?? 90,
        over_capacity_threshold_pct: s.over_capacity_threshold_pct ?? 100,
        capacity_basis: s.capacity_basis || 'DAILY',
        capacity_snapshot_max_age_hours: s.capacity_snapshot_max_age_hours ?? 24,
        default_forecast_method: s.default_forecast_method || 'COMPARABLE_DAY_AVG',
        comparable_weeks: s.comparable_weeks ?? 4,
        rolling_window_days: s.rolling_window_days ?? 7,
        min_observations: s.min_observations ?? 3,
        uncertainty_cv_pct: s.uncertainty_cv_pct ?? 25,
        anomaly_increase_pct: s.anomaly_increase_pct ?? 35,
        anomaly_decrease_pct: s.anomaly_decrease_pct ?? 30,
        trend_window_days: s.trend_window_days ?? 7,
        trend_change_pct: s.trend_change_pct ?? 20,
        morning_cutoff_hour: s.morning_cutoff_hour ?? 11,
        evening_cutoff_hour: s.evening_cutoff_hour ?? 21,
        operator_backdate_days: s.operator_backdate_days ?? 7,
        missing_lookback_days: s.missing_lookback_days ?? 3,
        standard_tanker_capacity_l: s.standard_tanker_capacity_l ?? 10000,
        default_daily_commitment_l: s.default_daily_commitment_l ?? '',
        excess_powder_stock_tonnes: s.excess_powder_stock_tonnes ?? 500,
        monsoon_rainfall_spike_mm: s.monsoon_rainfall_spike_mm ?? 25,
        surplus_alert_threshold_l: s.surplus_alert_threshold_l ?? 10000,
      })
    } catch (err) {
      setLoadError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [reset])

  useEffect(() => {
    loadSettings()
  }, [loadSettings])

  const onSubmit = async (values) => {
    setSaveError(null)
    const payload = {
      organization_name: values.organization_name.trim(),
      contact_email: values.contact_email.trim() || null,
      contact_phone: values.contact_phone.trim() || null,
      address: values.address.trim() || null,
      timezone: values.timezone.trim(),
      date_format: values.date_format,
      volume_unit: 'L',
      warning_threshold_pct: Number(values.warning_threshold_pct),
      high_risk_threshold_pct: Number(values.high_risk_threshold_pct),
      over_capacity_threshold_pct: Number(values.over_capacity_threshold_pct),
      capacity_basis: values.capacity_basis,
      capacity_snapshot_max_age_hours: Number(values.capacity_snapshot_max_age_hours),
      default_forecast_method: values.default_forecast_method,
      comparable_weeks: Number(values.comparable_weeks),
      rolling_window_days: Number(values.rolling_window_days),
      min_observations: Number(values.min_observations),
      uncertainty_cv_pct: Number(values.uncertainty_cv_pct),
      anomaly_increase_pct: Number(values.anomaly_increase_pct),
      anomaly_decrease_pct: Number(values.anomaly_decrease_pct),
      trend_window_days: Number(values.trend_window_days),
      trend_change_pct: Number(values.trend_change_pct),
      morning_cutoff_hour: Number(values.morning_cutoff_hour),
      evening_cutoff_hour: Number(values.evening_cutoff_hour),
      operator_backdate_days: Number(values.operator_backdate_days),
      missing_lookback_days: Number(values.missing_lookback_days),
      standard_tanker_capacity_l: Number(values.standard_tanker_capacity_l),
      default_daily_commitment_l:
        values.default_daily_commitment_l !== '' && values.default_daily_commitment_l != null
          ? Number(values.default_daily_commitment_l)
          : null,
      excess_powder_stock_tonnes: Number(values.excess_powder_stock_tonnes),
      monsoon_rainfall_spike_mm: Number(values.monsoon_rainfall_spike_mm),
      surplus_alert_threshold_l: Number(values.surplus_alert_threshold_l),
    }

    try {
      const updated = await settingsService.updateSettings(payload)
      updateLocalSettings(updated)
      if (updated?.organization?.name) {
        updateUserLocal((prev) =>
          prev
            ? {
                ...prev,
                organization: { ...prev.organization, name: updated.organization.name },
              }
            : prev
        )
      }
      toast.success('Cooperative settings saved.')
    } catch (err) {
      const parsed = extractApiError(err)
      applyServerFieldErrors(parsed.details, setError)
      setSaveError(parsed.message)
    }
  }

  if (loading) return <PageLoader label="Loading organization settings..." />
  if (loadError) return <ErrorState error={loadError} onRetry={loadSettings} />

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
      <PageHeader
        title="Cooperative Settings"
        subtitle="Configure organization profile, formatting, capacity thresholds, and forecasting rules."
        breadcrumbs={[{ label: 'Dashboard', to: '/admin' }, { label: 'Settings' }]}
        actions={
          <Button type="submit" loading={isSubmitting}>
            <Save className="h-4 w-4" />
            Save Settings
          </Button>
        }
      />

      {saveError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs font-medium text-red-800">
          {saveError}
        </div>
      )}

      {/* Organization & Formatting */}
      <Card>
        <CardHeader>
          <CardTitle>Organization Profile & Formatting</CardTitle>
          <CardDescription>Cooperative identity ({orgCode}) and display preferences</CardDescription>
        </CardHeader>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <FormField label="Organization Name" htmlFor="set-org-name" required error={errors.organization_name?.message}>
            <Input
              id="set-org-name"
              error={errors.organization_name?.message}
              {...register('organization_name', {
                required: 'Organization name is required',
                minLength: { value: 2, message: 'Minimum 2 characters' },
              })}
            />
          </FormField>

          <FormField label="Contact Email" htmlFor="set-email" error={errors.contact_email?.message}>
            <Input id="set-email" type="email" {...register('contact_email')} />
          </FormField>

          <FormField label="Contact Phone" htmlFor="set-phone" error={errors.contact_phone?.message}>
            <Input id="set-phone" {...register('contact_phone')} />
          </FormField>

          <FormField label="Timezone" htmlFor="set-tz" required error={errors.timezone?.message}>
            <Select id="set-tz" {...register('timezone', { required: 'Timezone is required' })}>
              {COMMON_TIMEZONES.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </Select>
          </FormField>

          <FormField label="Date Format" htmlFor="set-df" required error={errors.date_format?.message}>
            <Select id="set-df" {...register('date_format')}>
              <option value="DD MMM YYYY">DD MMM YYYY (09 Dec 2026)</option>
              <option value="DD-MM-YYYY">DD-MM-YYYY (09-12-2026)</option>
              <option value="YYYY-MM-DD">YYYY-MM-DD (2026-12-09)</option>
              <option value="MM/DD/YYYY">MM/DD/YYYY (12/09/2026)</option>
            </Select>
          </FormField>

          <FormField label="Volume Unit" htmlFor="set-unit">
            <Input id="set-unit" value="Litres (L)" disabled />
          </FormField>

          <FormField label="Address" htmlFor="set-address" className="sm:col-span-2 lg:col-span-3" error={errors.address?.message}>
            <Textarea id="set-address" rows={2} {...register('address')} />
          </FormField>
        </CardBody>
      </Card>

      {/* Capacity Thresholds */}
      <Card>
        <CardHeader>
          <CardTitle>Chilling Capacity Thresholds</CardTitle>
          <CardDescription>Control risk classification and snapshot freshness rules</CardDescription>
        </CardHeader>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <FormField label="Warning (%)" htmlFor="set-warn" required error={errors.warning_threshold_pct?.message}>
            <Input id="set-warn" type="number" step="0.1" {...register('warning_threshold_pct', { required: true })} />
          </FormField>
          <FormField label="High Risk (%)" htmlFor="set-high" required error={errors.high_risk_threshold_pct?.message}>
            <Input id="set-high" type="number" step="0.1" {...register('high_risk_threshold_pct', { required: true })} />
          </FormField>
          <FormField label="Over Capacity (%)" htmlFor="set-over" required error={errors.over_capacity_threshold_pct?.message}>
            <Input id="set-over" type="number" step="0.1" {...register('over_capacity_threshold_pct', { required: true })} />
          </FormField>
          <FormField label="Capacity Basis" htmlFor="set-basis" required>
            <Select id="set-basis" {...register('capacity_basis')}>
              <option value="DAILY">DAILY</option>
              <option value="PEAK_SHIFT">PEAK_SHIFT</option>
            </Select>
          </FormField>
          <FormField label="Max Snapshot Age (hrs)" htmlFor="set-age" required error={errors.capacity_snapshot_max_age_hours?.message}>
            <Input id="set-age" type="number" min="1" max="168" {...register('capacity_snapshot_max_age_hours', { required: true })} />
          </FormField>
        </CardBody>
      </Card>

      {/* Forecasting Defaults */}
      <Card>
        <CardHeader>
          <CardTitle>Forecasting Parameters</CardTitle>
          <CardDescription>Default algorithm and historical observation windows</CardDescription>
        </CardHeader>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <FormField label="Default Method" htmlFor="set-method" required>
            <Select id="set-method" {...register('default_forecast_method')}>
              <option value="SEASONAL_MULTI_FACTOR">Seasonal Multi-Factor</option>
              <option value="COMPARABLE_DAY_AVG">Comparable Day Avg</option>
              <option value="ROLLING_AVG">Rolling Avg</option>
              <option value="WEEKDAY_ADJUSTED_ROLLING">Weekday-Adjusted Rolling</option>
            </Select>
          </FormField>
          <FormField label="Comparable Weeks (2–12)" htmlFor="set-weeks" required error={errors.comparable_weeks?.message}>
            <Input id="set-weeks" type="number" min="2" max="12" {...register('comparable_weeks', { required: true })} />
          </FormField>
          <FormField label="Rolling Window Days (3–28)" htmlFor="set-roll" required error={errors.rolling_window_days?.message}>
            <Input id="set-roll" type="number" min="3" max="28" {...register('rolling_window_days', { required: true })} />
          </FormField>
          <FormField label="Min Observations (2–12)" htmlFor="set-minobs" required error={errors.min_observations?.message}>
            <Input id="set-minobs" type="number" min="2" max="12" {...register('min_observations', { required: true })} />
          </FormField>
          <FormField label="High Uncertainty CV (%)" htmlFor="set-cv" required error={errors.uncertainty_cv_pct?.message}>
            <Input id="set-cv" type="number" step="0.1" {...register('uncertainty_cv_pct', { required: true })} />
          </FormField>
        </CardBody>
      </Card>

      {/* Anomaly & Shift Cutoffs */}
      <Card>
        <CardHeader>
          <CardTitle>Anomaly Detection & Shift Rules</CardTitle>
          <CardDescription>Alert sensitivity and operator data-entry limits</CardDescription>
        </CardHeader>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <FormField label="Unusual Increase (%)" htmlFor="set-inc" required error={errors.anomaly_increase_pct?.message}>
            <Input id="set-inc" type="number" step="0.1" {...register('anomaly_increase_pct', { required: true })} />
          </FormField>
          <FormField label="Unusual Decrease (%)" htmlFor="set-dec" required error={errors.anomaly_decrease_pct?.message}>
            <Input id="set-dec" type="number" step="0.1" {...register('anomaly_decrease_pct', { required: true })} />
          </FormField>
          <FormField label="Trend Window (Days)" htmlFor="set-tw" required error={errors.trend_window_days?.message}>
            <Input id="set-tw" type="number" min="3" max="28" {...register('trend_window_days', { required: true })} />
          </FormField>
          <FormField label="Trend Change (%)" htmlFor="set-tc" required error={errors.trend_change_pct?.message}>
            <Input id="set-tc" type="number" step="0.1" {...register('trend_change_pct', { required: true })} />
          </FormField>
          <FormField label="Morning Cutoff Hour (0–23)" htmlFor="set-mch" required error={errors.morning_cutoff_hour?.message}>
            <Input id="set-mch" type="number" min="0" max="23" {...register('morning_cutoff_hour', { required: true })} />
          </FormField>
          <FormField label="Evening Cutoff Hour (0–23)" htmlFor="set-ech" required error={errors.evening_cutoff_hour?.message}>
            <Input id="set-ech" type="number" min="0" max="23" {...register('evening_cutoff_hour', { required: true })} />
          </FormField>
          <FormField label="Operator Backdate Limit (Days)" htmlFor="set-obd" required error={errors.operator_backdate_days?.message}>
            <Input id="set-obd" type="number" min="0" max="60" {...register('operator_backdate_days', { required: true })} />
          </FormField>
          <FormField label="Missing Lookback (Days)" htmlFor="set-mld" required error={errors.missing_lookback_days?.message}>
            <Input id="set-mld" type="number" min="1" max="14" {...register('missing_lookback_days', { required: true })} />
          </FormField>
        </CardBody>
      </Card>

      {/* Seasonal & Operational Planning Thresholds */}
      <Card>
        <CardHeader>
          <CardTitle>Seasonal & Operational Planning Thresholds</CardTitle>
          <CardDescription>Configurable assumptions for tanker dispatch, monsoon onset, and surplus inventory alerts</CardDescription>
        </CardHeader>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <FormField label="Standard Tanker (L)" htmlFor="set-tanker" required>
            <Input id="set-tanker" type="number" min="500" step="100" {...register('standard_tanker_capacity_l', { required: true })} />
          </FormField>
          <FormField label="Daily Commitment Fallback (L)" htmlFor="set-commit">
            <Input id="set-commit" type="number" min="0" step="100" placeholder="Optional" {...register('default_daily_commitment_l')} />
          </FormField>
          <FormField label="Excess Powder Threshold (t)" htmlFor="set-powder" required>
            <Input id="set-powder" type="number" min="0" step="10" {...register('excess_powder_stock_tonnes', { required: true })} />
          </FormField>
          <FormField label="Monsoon Rainfall Spike (mm)" htmlFor="set-rain" required>
            <Input id="set-rain" type="number" min="1" step="0.5" {...register('monsoon_rainfall_spike_mm', { required: true })} />
          </FormField>
          <FormField label="Surplus Alert Threshold (L)" htmlFor="set-surplus" required>
            <Input id="set-surplus" type="number" min="0" step="100" {...register('surplus_alert_threshold_l', { required: true })} />
          </FormField>
        </CardBody>
      </Card>
    </form>
  )
}
