import { useCallback, useEffect, useState } from 'react'
import { Activity, TrendingUp } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  Badge,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  KpiCard,
  PageHeader,
  Table,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { centresService } from '../../services/centresService'
import { dashboardService } from '../../services/dashboardService'
import { extractApiError } from '../../utils/errors'
import { formatMethod, formatPercent, formatShift } from '../../utils/formatters'
import { ForecastDetailDrawer } from './ForecastDetailDrawer'

export function OperatorForecastPage() {
  const { user } = useAuth()
  const { fmtDate, fmtLitres } = useSettings()

  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [forecasts, setForecasts] = useState([])
  const [perf, setPerf] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedForecastId, setSelectedForecastId] = useState(null)

  const centreId = user?.centre?.id

  const loadData = useCallback(async () => {
    if (!centreId) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [fcRes, perfRes] = await Promise.all([
        centresService.getCentreForecast(centreId, {
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        }),
        dashboardService.getForecastPerformance({ days: 14, centre_id: centreId }),
      ])
      setForecasts(fcRes?.forecasts || [])
      setPerf(perfRes)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [centreId, startDate, endDate])

  useEffect(() => {
    loadData()
  }, [loadData])

  if (!centreId) {
    return (
      <div className="space-y-6">
        <PageHeader title="My Forecast" />
        <EmptyState
          title="No collection centre assigned"
          description="Ask your cooperative administrator to assign you to a centre to view arrival forecasts."
        />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="My Centre Forecast"
        subtitle={`Arrival predictions and recent accuracy for ${user.centre.name} (${user.centre.centre_code}).`}
        breadcrumbs={[{ label: 'My Dashboard', to: '/centre' }, { label: 'My Forecast' }]}
      />

      {perf?.metrics && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard
            label="14-Day WAPE"
            value={formatPercent(perf.metrics.wape)}
            subtitle="Recent accuracy error"
            icon={Activity}
            tone="teal"
          />
          <KpiCard
            label="14-Day MAE"
            value={fmtLitres(perf.metrics.mae, 1)}
            subtitle={`${perf.metrics.observation_count} observations`}
            icon={TrendingUp}
          />
          <KpiCard
            label="Forecast Bias"
            value={formatPercent(perf.metrics.bias_pct)}
            subtitle="Positive = over-prediction"
          />
        </div>
      )}

      {error ? (
        <ErrorState error={error} onRetry={loadData} />
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Scheduled Forecasts</CardTitle>
              <CardDescription>Click any row to inspect method drivers and observations</CardDescription>
            </CardHeader>
            <CardBody className="border-b border-slate-100">
              <div className="flex flex-wrap items-center gap-3">
                <Input
                  type="date"
                  aria-label="Start date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="w-44"
                />
                <Input
                  type="date"
                  aria-label="End date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="w-44"
                />
              </div>
            </CardBody>
            <Table
              loading={loading}
              rows={forecasts}
              onRowClick={(r) => setSelectedForecastId(r.id)}
              emptyMessage="No forecasts available for this centre yet."
              columns={[
                { key: 'target_date', label: 'Target Date', render: (r) => <strong>{fmtDate(r.target_date)}</strong> },
                {
                  key: 'shift',
                  label: 'Shift',
                  render: (r) => <Badge tone={r.shift === 'DAILY' ? 'navy' : 'teal'}>{formatShift(r.shift)}</Badge>,
                },
                { key: 'predicted_litres', label: 'Predicted', align: 'right', render: (r) => <strong>{fmtLitres(r.predicted_litres)}</strong> },
                {
                  key: 'range',
                  label: 'Prediction Range',
                  align: 'right',
                  render: (r) =>
                    r.lower_bound != null && r.upper_bound != null
                      ? `${fmtLitres(r.lower_bound)} – ${fmtLitres(r.upper_bound)}`
                      : '—',
                },
                { key: 'model_name', label: 'Method', render: (r) => r.method_label || formatMethod(r.model_name) },
                {
                  key: 'data_sufficiency',
                  label: 'Confidence',
                  render: (r) => (
                    <Badge tone={r.data_sufficiency === 'SUFFICIENT' ? 'green' : 'amber'}>
                      {r.data_sufficiency}
                    </Badge>
                  ),
                },
              ]}
            />
          </Card>

          {perf?.series?.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Recent Forecast vs Actual</CardTitle>
              </CardHeader>
              <CardBody>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={perf.series.map((s) => ({
                        label: fmtDate(s.date),
                        actual_l: s.actual_l,
                        predicted_l: s.predicted_l,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                      <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                      <Tooltip formatter={(v, n) => [fmtLitres(v), n]} />
                      <Legend />
                      <Line type="monotone" dataKey="actual_l" name="Actual (L)" stroke="#14283D" strokeWidth={2.5} />
                      <Line type="monotone" dataKey="predicted_l" name="Forecast (L)" stroke="#159B91" strokeWidth={2} strokeDasharray="5 3" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardBody>
            </Card>
          )}
        </>
      )}

      <ForecastDetailDrawer
        forecastId={selectedForecastId}
        onClose={() => setSelectedForecastId(null)}
      />
    </div>
  )
}
