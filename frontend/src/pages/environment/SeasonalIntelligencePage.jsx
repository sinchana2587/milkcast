import { useCallback, useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { AlertTriangle, CloudRain, HeartPulse, Info, RefreshCw, Sprout } from 'lucide-react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  FormAlert,
  FormField,
  Input,
  KpiCard,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  Table,
  Textarea,
  useToast,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { useCentresList } from '../../hooks/useCentresList'
import { environmentService } from '../../services/environmentService'
import { extractApiError } from '../../utils/errors'
import { getTodayIso } from '../../utils/formatters'

function WeatherModal({ open, onClose, centres, today, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: {
      obs_date: today,
      centre_id: '',
      record_kind: 'OBSERVED',
      rainfall_mm: '',
      temp_avg_c: '',
      humidity_pct: '',
      monsoon_status: 'ACTIVE_MONSOON',
      condition: '',
    },
  })

  useEffect(() => {
    if (open) {
      setFormError(null)
      reset({
        obs_date: today,
        centre_id: '',
        record_kind: 'OBSERVED',
        rainfall_mm: '',
        temp_avg_c: '',
        humidity_pct: '',
        monsoon_status: 'ACTIVE_MONSOON',
        condition: '',
      })
    }
  }, [open, today, reset])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await environmentService.recordWeather({
        obs_date: v.obs_date,
        centre_id: v.centre_id ? Number(v.centre_id) : null,
        record_kind: v.record_kind,
        rainfall_mm: v.rainfall_mm !== '' ? Number(v.rainfall_mm) : null,
        temp_avg_c: v.temp_avg_c !== '' ? Number(v.temp_avg_c) : null,
        humidity_pct: v.humidity_pct !== '' ? Number(v.humidity_pct) : null,
        monsoon_status: v.monsoon_status || null,
        condition: v.condition.trim() || null,
      })
      toast.success('Weather observation saved.')
      onSaved()
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Log Weather Observation / Forecast"
      description="Tag entries explicitly as Observed or Forecast weather."
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="weather-form" loading={isSubmitting}>Save Record</Button>
        </>
      }
    >
      <form id="weather-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Date" htmlFor="w-date" required>
            <Input id="w-date" type="date" {...register('obs_date', { required: true })} />
          </FormField>
          <FormField label="Kind" htmlFor="w-kind">
            <Select id="w-kind" {...register('record_kind')}>
              <option value="OBSERVED">Observed Weather</option>
              <option value="FORECAST">Forecast Weather</option>
            </Select>
          </FormField>
          <FormField label="Rainfall (mm)" htmlFor="w-rain">
            <Input id="w-rain" type="number" step="0.1" min="0" {...register('rainfall_mm')} />
          </FormField>
          <FormField label="Avg Temp (C)" htmlFor="w-temp">
            <Input id="w-temp" type="number" step="0.1" {...register('temp_avg_c')} />
          </FormField>
          <FormField label="Humidity (%)" htmlFor="w-hum">
            <Input id="w-hum" type="number" step="0.1" min="0" max="100" {...register('humidity_pct')} />
          </FormField>
          <FormField label="Monsoon Status" htmlFor="w-mon">
            <Select id="w-mon" {...register('monsoon_status')}>
              <option value="DRY">Dry</option>
              <option value="PRE_MONSOON">Pre-Monsoon</option>
              <option value="ONSET">Monsoon Onset</option>
              <option value="ACTIVE_MONSOON">Active Monsoon</option>
              <option value="POST_MONSOON">Post-Monsoon</option>
            </Select>
          </FormField>
        </div>
        <FormField label="Centre Scope" htmlFor="w-cen">
          <Select id="w-cen" {...register('centre_id')}>
            <option value="">Union-wide</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>{c.centre_code} — {c.name}</option>
            ))}
          </Select>
        </FormField>
        <FormField label="Condition / Notes" htmlFor="w-cond">
          <Input id="w-cond" placeholder="Moderate monsoon rain" {...register('condition')} />
        </FormField>
      </form>
    </Modal>
  )
}

function EnvObservationModal({ open, onClose, today, onSaved }) {
  const toast = useToast()
  const [formError, setFormError] = useState(null)
  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm({
    defaultValues: {
      obs_date: today,
      fodder_availability: 'ADEQUATE',
      fodder_quality: 'GOOD',
      herd_health_status: 'NORMAL',
      active_farmer_count: '',
      productive_animals_delta_pct: '',
      lactation_early_pct: '',
      lactation_mid_pct: '',
      lactation_late_pct: '',
      lactation_dry_pct: '',
      notes: '',
    },
  })

  useEffect(() => {
    if (open) setFormError(null)
  }, [open])

  const onSubmit = async (v) => {
    setFormError(null)
    try {
      await environmentService.recordObservation({
        obs_date: v.obs_date,
        fodder_availability: v.fodder_availability || null,
        fodder_quality: v.fodder_quality || null,
        herd_health_status: v.herd_health_status || null,
        active_farmer_count: v.active_farmer_count !== '' ? Number(v.active_farmer_count) : null,
        productive_animals_delta_pct: v.productive_animals_delta_pct !== '' ? Number(v.productive_animals_delta_pct) : null,
        lactation_early_pct: v.lactation_early_pct !== '' ? Number(v.lactation_early_pct) : null,
        lactation_mid_pct: v.lactation_mid_pct !== '' ? Number(v.lactation_mid_pct) : null,
        lactation_late_pct: v.lactation_late_pct !== '' ? Number(v.lactation_late_pct) : null,
        lactation_dry_pct: v.lactation_dry_pct !== '' ? Number(v.lactation_dry_pct) : null,
        notes: v.notes.trim() || null,
      })
      toast.success('Field fodder & herd-health observation saved.')
      reset()
      onSaved()
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Log Fodder, Herd Health & Lactation Observation"
      description="Capture aggregated union/society field indicators without personal farmer PII."
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="env-obs-form" loading={isSubmitting}>Save Observation</Button>
        </>
      }
    >
      <form id="env-obs-form" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <FormAlert message={formError} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Observation Date" htmlFor="eo-date" required>
            <Input id="eo-date" type="date" {...register('obs_date', { required: true })} />
          </FormField>
          <FormField label="Fodder Availability" htmlFor="eo-fa">
            <Select id="eo-fa" {...register('fodder_availability')}>
              <option value="ADEQUATE">Adequate</option>
              <option value="MODERATE">Moderate</option>
              <option value="SHORTAGE">Shortage</option>
              <option value="CRITICAL">Critical Shortage</option>
            </Select>
          </FormField>
          <FormField label="Fodder Quality" htmlFor="eo-fq">
            <Select id="eo-fq" {...register('fodder_quality')}>
              <option value="GOOD">Good</option>
              <option value="AVERAGE">Average</option>
              <option value="POOR">Poor</option>
            </Select>
          </FormField>
          <FormField label="Herd Health Status" htmlFor="eo-hh">
            <Select id="eo-hh" {...register('herd_health_status')}>
              <option value="NORMAL">Normal</option>
              <option value="HEAT_STRESS">Heat Stress</option>
              <option value="MODERATE_ISSUE">Moderate Illness Reported</option>
              <option value="DISEASE_OUTBREAK">Disease Outbreak</option>
            </Select>
          </FormField>
          <FormField label="Active Producers" htmlFor="eo-af">
            <Input id="eo-af" type="number" min="0" {...register('active_farmer_count')} />
          </FormField>
          <FormField label="Productive Herd Change (%)" htmlFor="eo-pd">
            <Input id="eo-pd" type="number" step="0.1" placeholder="e.g. 5.5 or -4.0" {...register('productive_animals_delta_pct')} />
          </FormField>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <FormField label="Early Lactation %" htmlFor="eo-le">
            <Input id="eo-le" type="number" step="0.1" min="0" max="100" {...register('lactation_early_pct')} />
          </FormField>
          <FormField label="Mid Lactation %" htmlFor="eo-lm">
            <Input id="eo-lm" type="number" step="0.1" min="0" max="100" {...register('lactation_mid_pct')} />
          </FormField>
          <FormField label="Late Lactation %" htmlFor="eo-ll">
            <Input id="eo-ll" type="number" step="0.1" min="0" max="100" {...register('lactation_late_pct')} />
          </FormField>
          <FormField label="Dry Period %" htmlFor="eo-ld">
            <Input id="eo-ld" type="number" step="0.1" min="0" max="100" {...register('lactation_dry_pct')} />
          </FormField>
        </div>

        <FormField label="Field Remarks" htmlFor="eo-notes">
          <Textarea id="eo-notes" rows={2} {...register('notes')} />
        </FormField>
      </form>
    </Modal>
  )
}

export function SeasonalIntelligencePage() {
  const { user } = useAuth()
  const { settings, fmtDate } = useSettings()
  const toast = useToast()
  const isManagerOrAdmin = user?.role === 'ADMIN' || user?.role === 'PROCUREMENT_MANAGER'
  const centres = useCentresList({ enabled: isManagerOrAdmin })
  const today = settings?.today || getTodayIso()

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [refContext, setRefContext] = useState(null)
  const [syncing, setSyncing] = useState(false)
  const [weatherOpen, setWeatherOpen] = useState(false)
  const [envOpen, setEnvOpen] = useState(false)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, ref] = await Promise.all([
        environmentService.getOverview({ days: 30 }),
        environmentService.getReferenceContext().catch(() => null),
      ])
      setData(ov)
      setRefContext(ref)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleSyncWeather = async () => {
    setSyncing(true)
    try {
      const res = await environmentService.syncWeather({})
      if (res.status === 'OK') {
        toast.success(res.message)
        loadData()
      } else {
        toast.error(res.message || 'External weather API unavailable.')
      }
    } catch (err) {
      toast.error(extractApiError(err).message)
    } finally {
      setSyncing(false)
    }
  }

  if (loading) return <PageLoader label="Loading seasonal and monsoon intelligence..." />
  if (error) return <ErrorState error={error} onRetry={loadData} />

  const summary = data?.summary || {}
  const chartRows = [...(data?.weather || [])]
    .sort((a, b) => a.obs_date.localeCompare(b.obs_date))
    .map((w) => ({
      label: fmtDate(w.obs_date),
      observed_rain: w.record_kind === 'OBSERVED' ? w.rainfall_mm : null,
      forecast_rain: w.record_kind === 'FORECAST' ? w.rainfall_mm : null,
      temp_avg_c: w.temp_avg_c,
    }))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Seasonal & Environmental Intelligence"
        subtitle="Monsoon onset detection, rainfall trends, fodder supply, herd health, and lactation indicators."
        actions={
          <div className="flex flex-wrap gap-2">
            {isManagerOrAdmin && (
              <Button variant="outline" size="sm" onClick={handleSyncWeather} loading={syncing}>
                <RefreshCw className="h-3.5 w-3.5" />
                Sync Open-Meteo
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={() => setWeatherOpen(true)}>
              <CloudRain className="h-3.5 w-3.5" />
              Log Weather
            </Button>
            <Button size="sm" onClick={() => setEnvOpen(true)}>
              <Sprout className="h-3.5 w-3.5" />
              Log Fodder & Herd
            </Button>
          </div>
        }
      />

      {summary.turning_point_detected && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 space-y-1.5">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle className="h-4 w-4 text-[#D69A28]" />
            <span>Seasonal Turning Point Detected — Monsoon Phase: {summary.monsoon_status}</span>
          </div>
          <ul className="list-disc pl-5 space-y-0.5">
            {summary.turning_point_reasons?.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
          <p className="text-[11px] text-amber-800">{summary.causation_disclaimer}</p>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard
          label="Monsoon Status"
          value={String(summary.monsoon_status || 'UNKNOWN').replace(/_/g, ' ')}
          subtitle={summary.turning_point_detected ? 'Transition signal active' : 'Normal pattern'}
          icon={CloudRain}
          tone={summary.turning_point_detected ? 'amber' : 'teal'}
        />
        <KpiCard
          label="7-Day Rainfall (Obs / Fcst)"
          value={summary.observed_rainfall_7d_mm != null ? `${summary.observed_rainfall_7d_mm} mm` : '—'}
          subtitle={`Forecast next 7d: ${summary.forecast_rainfall_7d_mm != null ? `${summary.forecast_rainfall_7d_mm} mm` : 'N/A'}`}
        />
        <KpiCard
          label="Procurement Momentum"
          value={summary.procurement_momentum_pct != null ? `${summary.procurement_momentum_pct > 0 ? '+' : ''}${summary.procurement_momentum_pct}%` : '—'}
          subtitle="7-day avg vs trailing baseline"
        />
        <KpiCard
          label="Fodder Availability"
          value={summary.latest_fodder_availability || 'MISSING'}
          subtitle={`Quality: ${summary.latest_fodder_quality || 'Not reported'}`}
          icon={Sprout}
          tone={summary.latest_fodder_availability === 'SHORTAGE' || summary.latest_fodder_availability === 'CRITICAL' ? 'red' : 'green'}
        />
        <KpiCard
          label="Herd Health / THI"
          value={summary.latest_herd_health || 'MISSING'}
          subtitle={`Heat Index (THI): ${summary.heat_stress_thi ?? 'N/A'}`}
          icon={HeartPulse}
        />
      </div>

      {summary.missing_indicators?.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-700">
          <strong className="text-slate-900">Data Completeness Notice:</strong>{' '}
          {summary.missing_indicators.join(' · ')}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Observed vs Forecast Rainfall & Temperature</CardTitle>
            <CardDescription>Source-tagged meteorological series (measured vs forecast kept separate)</CardDescription>
          </CardHeader>
          <CardBody>
            {chartRows.length === 0 ? (
              <EmptyState title="No weather data recorded" description="Sync Open-Meteo or enter manual district weather records." />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="observed_rain" name="Observed Rain (mm)" fill="#143A2F" />
                    <Bar dataKey="forecast_rain" name="Forecast Rain (mm)" fill="#159B91" fillOpacity={0.5} />
                    <Line type="monotone" dataKey="temp_avg_c" name="Avg Temp (C)" stroke="#D69A28" strokeWidth={2} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Fodder, Herd-Health & Lactation Logs</CardTitle>
            <CardDescription>Latest aggregated field indicators</CardDescription>
          </CardHeader>
          <Table
            rows={data?.observations || []}
            emptyMessage="No environmental or herd observations recorded yet."
            columns={[
              { key: 'obs_date', label: 'Date', render: (r) => fmtDate(r.obs_date) },
              {
                key: 'fodder_availability',
                label: 'Fodder',
                render: (r) => (
                  <Badge tone={r.fodder_availability === 'ADEQUATE' ? 'green' : 'amber'}>
                    {r.fodder_availability || '—'}
                  </Badge>
                ),
              },
              { key: 'herd_health_status', label: 'Herd Health', render: (r) => r.herd_health_status || '—' },
              { key: 'active_farmer_count', label: 'Producers', align: 'right', render: (r) => r.active_farmer_count ?? '—' },
              { key: 'source', label: 'Source', render: (r) => <span className="font-mono text-[11px]">{r.source}</span> },
            ]}
          />
        </Card>
      </div>

      {refContext && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Info className="h-4 w-4 text-[#159B91]" />
              {refContext.source_label}
            </CardTitle>
          </CardHeader>
          <CardBody className="grid grid-cols-1 gap-4 text-xs text-slate-700 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-1">
              <p className="font-bold text-slate-900">KMF Reference Figures</p>
              <p>{refContext.kmf_reference.reported_peak_note}</p>
              <p>Reported unsold stock: ~{refContext.kmf_reference.reported_unsold_powder_tonnes} t powder &amp; ~{refContext.kmf_reference.reported_unsold_butter_tonnes} t butter.</p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-1">
              <p className="font-bold text-slate-900">MyMUL / MANMUL Reference Figures</p>
              <p>Baseline ~9.3 lakh L/day across ~1,00,000 producers and {refContext.mymul_manmul_reference.village_societies_approx} village societies; post-monsoon expectation {refContext.mymul_manmul_reference.post_monsoon_expected_range_l}.</p>
              <p>{refContext.mymul_manmul_reference.monsoon_surge_example}</p>
            </div>
          </CardBody>
        </Card>
      )}

      <WeatherModal
        open={weatherOpen}
        onClose={() => setWeatherOpen(false)}
        centres={centres}
        today={today}
        onSaved={loadData}
      />
      <EnvObservationModal
        open={envOpen}
        onClose={() => setEnvOpen(false)}
        today={today}
        onSaved={loadData}
      />
    </div>
  )
}
