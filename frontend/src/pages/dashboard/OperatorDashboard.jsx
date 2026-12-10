import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  Bell,
  Building2,
  Droplets,
  PlusCircle,
  RefreshCw,
  ThermometerSnowflake,
  TrendingUp,
} from 'lucide-react'
import {
  Area,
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
  AlertStatusBadge,
  Button,
  Card,
  CardBody,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  KpiCard,
  PageHeader,
  PageLoader,
  RiskBadge,
  SeverityBadge,
} from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import { dashboardService } from '../../services/dashboardService'
import { extractApiError } from '../../utils/errors'
import { formatPercent, formatShift } from '../../utils/formatters'

export function OperatorDashboard() {
  const { user } = useAuth()
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [overview, setOverview] = useState(null)
  const [trends, setTrends] = useState(null)
  const [outlook, setOutlook] = useState(null)

  const hasCentre = Boolean(user?.centre?.id)

  const loadData = useCallback(async () => {
    if (!hasCentre) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [ov, tr, out] = await Promise.all([
        dashboardService.getOverview(),
        dashboardService.getCollectionTrends({ centre_id: user.centre.id }),
        dashboardService.getForecastOutlook({ days: 7, centre_id: user.centre.id }),
      ])
      setOverview(ov)
      setTrends(tr)
      setOutlook(out)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [hasCentre, user?.centre?.id])

  useEffect(() => {
    loadData()
  }, [loadData])

  const trendData = useMemo(() => {
    if (!trends?.series) return []
    const rollingMap = new Map((trends.rolling_7_day || []).map((r) => [r.date, r.value]))
    return trends.series.map((s) => ({
      label: fmtDate(s.date),
      morning_l: s.morning_l ?? 0,
      evening_l: s.evening_l ?? 0,
      rolling_7d: rollingMap.get(s.date) ?? null,
    }))
  }, [trends, fmtDate])

  const outlookData = useMemo(() => {
    if (!outlook?.series) return []
    return outlook.series.map((s) => ({
      label: fmtDate(s.date),
      predicted_l: s.predicted_l,
      lower_l: s.lower_l,
      upper_l: s.upper_l,
    }))
  }, [outlook, fmtDate])

  if (!hasCentre) {
    return (
      <div className="space-y-6">
        <PageHeader title="My Dashboard" subtitle="Centre operator workspace" />
        <EmptyState
          icon={Building2}
          title="No collection centre assigned"
          description="Your account is active, but no collection centre is currently assigned to you. Contact your cooperative administrator to assign a centre."
        />
      </div>
    )
  }

  if (loading) {
    return <PageLoader label="Loading your centre dashboard..." />
  }

  if (error) {
    return <ErrorState error={error} onRetry={loadData} />
  }

  const kpis = overview?.kpis || {}
  const centreCapacity = overview?.highest_risk?.[0] || null

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${user.centre.name} (${user.centre.centre_code})`}
        subtitle={
          overview?.today
            ? `Operating date: ${fmtDate(overview.today)} · Updated ${fmtDateTime(overview.generated_at)}`
            : 'Shift collections, forecast arrivals, and chilling capacity status'
        }
        actions={
          <>
            <Button variant="outline" size="sm" onClick={loadData}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Link to="/centre/capacity">
              <Button variant="secondary" size="sm">
                <ThermometerSnowflake className="h-3.5 w-3.5" />
                Update Capacity
              </Button>
            </Link>
            <Link to="/centre/collect">
              <Button size="sm">
                <PlusCircle className="h-3.5 w-3.5" />
                Record Collection
              </Button>
            </Link>
          </>
        }
      />

      {!user.centre.is_active && (
        <div
          role="status"
          className="flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-[#D69A28]" />
          <span>This collection centre is currently marked inactive. New collection entries are paused.</span>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Today's Collection"
          value={fmtLitres(kpis.today_collection_l)}
          subtitle={`AM ${fmtLitres(kpis.today_morning_l)} · PM ${fmtLitres(kpis.today_evening_l)}`}
          icon={Droplets}
          tone="teal"
        />
        <KpiCard
          label="Tomorrow's Forecast"
          value={fmtLitres(kpis.tomorrow_predicted_l)}
          subtitle={
            overview?.tomorrow ? `Target date ${fmtDate(overview.tomorrow)}` : 'Next day arrival estimate'
          }
          icon={TrendingUp}
          tone="default"
        />
        <KpiCard
          label="Available Chilling"
          value={fmtLitres(centreCapacity?.available_capacity_l ?? kpis.total_available_capacity_l)}
          subtitle={
            centreCapacity
              ? `Utilization ${formatPercent(centreCapacity.utilization_pct)} · Snapshot ${centreCapacity.snapshot_status}`
              : `Installed ${fmtLitres(kpis.total_installed_capacity_l)}`
          }
          icon={ThermometerSnowflake}
          tone={
            centreCapacity?.risk_level === 'OVER_CAPACITY' || centreCapacity?.risk_level === 'HIGH_RISK'
              ? 'red'
              : centreCapacity?.risk_level === 'WARNING'
              ? 'amber'
              : 'green'
          }
        />
        <KpiCard
          label="Open Alerts"
          value={overview?.open_alerts ?? 0}
          subtitle={
            centreCapacity ? `Capacity Risk: ${centreCapacity.risk_level}` : 'Active centre notifications'
          }
          icon={Bell}
          tone={(overview?.open_alerts ?? 0) > 0 ? 'amber' : 'green'}
        />
      </div>

      {/* Capacity Status Banner Card */}
      {centreCapacity && (
        <Card>
          <CardBody className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5">
                <span className="text-sm font-semibold text-slate-900">
                  Tomorrow's Chilling Readiness
                </span>
                <RiskBadge level={centreCapacity.risk_level} />
              </div>
              <p className="text-xs text-slate-600">{centreCapacity.risk_reason}</p>
            </div>
            <div className="flex items-center gap-6 text-xs">
              <div>
                <p className="text-slate-500">Predicted Milk</p>
                <p className="font-semibold text-slate-900 tabular-nums">
                  {fmtLitres(centreCapacity.predicted_milk_l)}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Available Capacity</p>
                <p className="font-semibold text-slate-900 tabular-nums">
                  {fmtLitres(centreCapacity.available_capacity_l)}
                </p>
              </div>
              <Link to="/centre/capacity">
                <Button variant="outline" size="sm">View Capacity</Button>
              </Link>
            </div>
          </CardBody>
        </Card>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Centre Collection Trends</CardTitle>
            <CardDescription>Morning & evening volumes with 7-day rolling average</CardDescription>
          </CardHeader>
          <CardBody>
            {trendData.length === 0 ? (
              <EmptyState title="No recent collections" description="Record morning or evening shift milk arrivals." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={trendData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip
                      formatter={(val, name) => [fmtLitres(val), name]}
                      contentStyle={{ borderRadius: '8px', borderColor: '#E2E8F0', fontSize: '12px' }}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="morning_l" name="Morning (L)" stackId="s" fill="#159B91" />
                    <Bar dataKey="evening_l" name="Evening (L)" stackId="s" fill="#14283D" radius={[3, 3, 0, 0]} />
                    <Line type="monotone" dataKey="rolling_7d" name="7-Day Avg" stroke="#D69A28" strokeWidth={2} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            action={
              <Link to="/centre/forecast" className="text-xs font-medium text-[#159B91] hover:underline">
                Full Forecast
              </Link>
            }
          >
            <CardTitle>7-Day Forecast Outlook</CardTitle>
            <CardDescription>Expected arrivals at {user.centre.name}</CardDescription>
          </CardHeader>
          <CardBody>
            {outlookData.length === 0 ? (
              <EmptyState title="No forecasts available yet" description="Forecasts appear once generated by your cooperative admin." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={outlookData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip
                      formatter={(val, name) => [fmtLitres(val), name]}
                      contentStyle={{ borderRadius: '8px', borderColor: '#E2E8F0', fontSize: '12px' }}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Area type="monotone" dataKey="upper_l" name="Upper Bound" stroke="none" fill="#159B91" fillOpacity={0.14} />
                    <Line type="monotone" dataKey="predicted_l" name="Predicted (L)" stroke="#159B91" strokeWidth={2.5} dot={{ r: 3.5 }} />
                    <Line type="monotone" dataKey="lower_l" name="Lower Bound" stroke="#94A3B8" strokeDasharray="4 4" dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Bottom Row: Alerts & Recent Entries */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            action={
              <Link to="/centre/alerts" className="text-xs font-medium text-[#159B91] hover:underline">
                View All
              </Link>
            }
          >
            <CardTitle>My Alerts</CardTitle>
            <CardDescription>Warnings and recommendations for your centre</CardDescription>
          </CardHeader>
          <CardBody className="p-0">
            {!overview?.recent_alerts?.length ? (
              <div className="p-5">
                <EmptyState icon={Bell} title="No active alerts" description="No alerts triggered for your centre." />
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {overview.recent_alerts.map((alert) => (
                  <li key={alert.id} className="px-5 py-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-900">{alert.title}</span>
                      <div className="flex items-center gap-1.5">
                        <SeverityBadge severity={alert.severity} />
                        <AlertStatusBadge status={alert.status} />
                      </div>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{alert.message}</p>
                    {alert.recommendation && (
                      <p className="mt-1 text-[11px] font-medium text-[#0F766E]">
                        Recommendation: {alert.recommendation}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            action={
              <Link to="/centre/history" className="text-xs font-medium text-[#159B91] hover:underline">
                Full History
              </Link>
            }
          >
            <CardTitle>Recent Collections & Missing Shifts</CardTitle>
            <CardDescription>Latest recorded entries</CardDescription>
          </CardHeader>
          <CardBody className="space-y-4">
            {overview?.missing_entries?.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <p className="font-semibold">Missing shift entries ({overview.missing_entries.length})</p>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {overview.missing_entries.slice(0, 4).map((m, idx) => (
                    <span key={idx} className="rounded bg-white/80 px-2 py-0.5 font-medium">
                      {fmtDate(m.date)} · {formatShift(m.shift)}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {!overview?.recent_collections?.length ? (
              <EmptyState title="No collections yet" description="Submit your first shift collection." />
            ) : (
              <ul className="divide-y divide-slate-100">
                {overview.recent_collections.map((col) => (
                  <li key={col.id} className="flex items-center justify-between py-2.5 text-xs">
                    <div>
                      <p className="font-semibold text-slate-900">
                        {fmtDate(col.collection_date)} · {formatShift(col.shift)}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {col.farmer_count != null ? `${col.farmer_count} farmers` : 'Farmer count n/a'}
                      </p>
                    </div>
                    <span className="text-sm font-bold text-slate-900 tabular-nums">
                      {fmtLitres(col.quantity_l)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  )
}
