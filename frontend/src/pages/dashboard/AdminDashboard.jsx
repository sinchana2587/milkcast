import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Bell,
  Building2,
  CloudRain,
  Droplets,
  MapPin,
  PlusCircle,
  RefreshCw,
  Scale,
  ThermometerSnowflake,
  TrendingUp,
} from 'lucide-react'
import {
  AlertStatusBadge,
  Badge,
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
import { formatAlertType, formatPercent, formatShift } from '../../utils/formatters'
import { AdminDashboardCharts } from './AdminDashboardCharts'

export function AdminDashboard() {
  const { user } = useAuth()
  const { fmtDate, fmtDateTime, fmtLitres } = useSettings()
  const isAdmin = user?.role === 'ADMIN'
  const basePath = isAdmin ? '/admin' : '/manager'
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [overview, setOverview] = useState(null)
  const [trends, setTrends] = useState(null)
  const [outlook, setOutlook] = useState(null)
  const [perf, setPerf] = useState(null)
  const [comparison, setComparison] = useState(null)
  const [societyContributions, setSocietyContributions] = useState(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, tr, out, pf, cmp, soc] = await Promise.all([
        dashboardService.getOverview(),
        dashboardService.getCollectionTrends(),
        dashboardService.getForecastOutlook({ days: 7 }),
        dashboardService.getForecastPerformance({ days: 14 }),
        dashboardService.getCentreComparison(),
        dashboardService.getSocietyContributions(),
      ])
      setOverview(ov)
      setTrends(tr)
      setOutlook(out)
      setPerf(pf)
      setComparison(cmp)
      setSocietyContributions(soc)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  if (loading) {
    return <PageLoader label="Loading cooperative intelligence overview..." />
  }

  if (error) {
    return <ErrorState error={error} onRetry={loadData} />
  }

  const kpis = overview?.kpis || {}

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cooperative Operations Dashboard"
        subtitle={
          overview?.today
            ? `Operating date: ${fmtDate(overview.today)} · Updated ${fmtDateTime(overview.generated_at)}`
            : 'Real-time milk arrivals, chilling capacity, and forecast readiness'
        }
        actions={
          <>
            <Button variant="outline" size="sm" onClick={loadData}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            {isAdmin ? (
              <Link to="/admin/collections/new">
                <Button size="sm">
                  <PlusCircle className="h-3.5 w-3.5" />
                  Record Collection
                </Button>
              </Link>
            ) : (
              <Link to={`${basePath}/surplus-shortfall`}>
                <Button size="sm">
                  <Scale className="h-3.5 w-3.5" />
                  Surplus & Shortfall
                </Button>
              </Link>
            )}
          </>
        }
      />

      {/* Primary KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
        <KpiCard
          label="Today's Arrivals"
          value={fmtLitres(kpis.today_collection_l)}
          subtitle={`AM ${fmtLitres(kpis.today_morning_l)} · PM ${fmtLitres(kpis.today_evening_l)} (${kpis.today_records ?? 0}/${kpis.expected_records_today ?? 0} shifts)`}
          icon={Droplets}
          tone="teal"
        />
        <KpiCard
          label="Tomorrow's Forecast"
          value={fmtLitres(kpis.tomorrow_predicted_l)}
          subtitle={`Across ${kpis.tomorrow_forecast_centres ?? 0} of ${kpis.active_centres ?? 0} active centres`}
          icon={TrendingUp}
          tone="default"
        />
        <KpiCard
          label="Available Chilling"
          value={fmtLitres(kpis.total_available_capacity_l)}
          subtitle={`Installed ${fmtLitres(kpis.total_installed_capacity_l)} · ${kpis.centres_missing_capacity ?? 0} missing`}
          icon={ThermometerSnowflake}
          tone={kpis.centres_missing_capacity > 0 ? 'amber' : 'green'}
        />
        <KpiCard
          label="At-Risk Centres & Alerts"
          value={`${kpis.at_risk_centres ?? 0} / ${overview?.open_alerts ?? 0}`}
          subtitle={`${kpis.at_risk_centres ?? 0} at-risk centres · ${overview?.open_alerts ?? 0} open alerts`}
          icon={AlertTriangle}
          tone={(kpis.at_risk_centres ?? 0) > 0 ? 'red' : 'green'}
        />
        <KpiCard
          label="Forecast Accuracy (WAPE)"
          value={formatPercent(kpis.forecast_wape_pct)}
          subtitle={
            kpis.forecast_mae_l != null
              ? `MAE ${fmtLitres(kpis.forecast_mae_l, 1)} (${kpis.forecast_observations ?? 0} obs)`
              : 'No matched actuals yet'
          }
          icon={Activity}
          tone="default"
        />
      </div>

      {/* Agritech Procurement & Seasonal Intelligence KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Yesterday & 7-Day Avg"
          value={fmtLitres(kpis.yesterday_collection_l)}
          subtitle={`7d avg ${fmtLitres(kpis.week_avg_collection_l)} · 30d avg ${fmtLitres(kpis.month_avg_collection_l)}`}
          icon={Droplets}
        />
        <KpiCard
          label="Active Network & Farmers"
          value={`${kpis.active_societies ?? 0} Societies`}
          subtitle={`${kpis.active_centres ?? 0} active centres · ${kpis.active_farmers_total != null ? `${kpis.active_farmers_total.toLocaleString()} producers` : 'Farmer count n/a'}`}
          icon={MapPin}
        />
        <KpiCard
          label="Seasonal & Chilling Pressure"
          value={kpis.monsoon_status ? kpis.monsoon_status.replaceAll('_', ' ') : 'BASELINE'}
          subtitle={`Utilisation ${formatPercent(kpis.capacity_utilization_pct)} · Δ ${kpis.expected_change_pct != null ? `${kpis.expected_change_pct > 0 ? '+' : ''}${kpis.expected_change_pct}%` : '—'}`}
          icon={CloudRain}
          tone={kpis.turning_point_detected ? 'amber' : 'default'}
        />
        <KpiCard
          label="Surplus / Shortfall Outlook"
          value={
            (kpis.potential_surplus_l ?? 0) > 0
              ? `+${fmtLitres(kpis.potential_surplus_l)}`
              : (kpis.potential_shortfall_l ?? 0) > 0
                ? `-${fmtLitres(kpis.potential_shortfall_l)}`
                : 'Balanced'
          }
          subtitle={`${kpis.high_risk_alerts ?? 0} high/critical alerts open`}
          icon={Scale}
          tone={
            (kpis.potential_surplus_l ?? 0) > 0 || (kpis.potential_shortfall_l ?? 0) > 0
              ? 'amber'
              : 'green'
          }
        />
      </div>

      <AdminDashboardCharts
        trends={trends}
        outlook={outlook}
        perf={perf}
        comparison={comparison}
        societyContributions={societyContributions}
        basePath={basePath}
      />

      {/* Operational Lists Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader
            action={
              <Link to={`${basePath}/capacity`} className="text-xs font-medium text-[#159B91] hover:underline">
                All Centres
              </Link>
            }
          >
            <CardTitle>Capacity Risk Watchlist</CardTitle>
            <CardDescription>Tomorrow ({fmtDate(overview?.tomorrow)})</CardDescription>
          </CardHeader>
          <CardBody className="p-0">
            {!overview?.highest_risk?.length ? (
              <div className="p-5">
                <EmptyState icon={Building2} title="No capacity risk data" description="Submit tank snapshots and generate forecasts to monitor risk." />
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {overview.highest_risk.map((item) => (
                  <li key={item.centre_id} className="flex items-center justify-between gap-3 px-5 py-3.5 hover:bg-slate-50/70">
                    <div className="min-w-0">
                      <Link
                        to={`${basePath}/centres/${item.centre_id}`}
                        className="block truncate text-sm font-semibold text-slate-900 hover:text-[#159B91]"
                      >
                        {item.centre_name}
                      </Link>
                      <p className="mt-0.5 text-xs text-slate-500 tabular-nums">
                        Pred: {fmtLitres(item.predicted_milk_l)} · Avail: {fmtLitres(item.available_capacity_l)}
                      </p>
                    </div>
                    <div className="text-right shrink-0 space-y-1">
                      <RiskBadge level={item.risk_level} />
                      <p className="text-[11px] font-medium text-slate-500 tabular-nums">
                        {formatPercent(item.utilization_pct)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader
            action={
              <Link to={`${basePath}/alerts`} className="text-xs font-medium text-[#159B91] hover:underline">
                Manage Alerts
              </Link>
            }
          >
            <CardTitle>Recent Alerts</CardTitle>
            <CardDescription>{overview?.open_alerts ?? 0} currently open</CardDescription>
          </CardHeader>
          <CardBody className="p-0">
            {!overview?.recent_alerts?.length ? (
              <div className="p-5">
                <EmptyState icon={Bell} title="No active alerts" description="All centres are operating within configured thresholds." />
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {overview.recent_alerts.map((alert) => (
                  <li key={alert.id} className="px-5 py-3.5 hover:bg-slate-50/70">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-semibold text-slate-800">
                        {alert.centre_name}
                      </span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <SeverityBadge severity={alert.severity} />
                        <AlertStatusBadge status={alert.status} />
                      </div>
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-700 line-clamp-1">{alert.title}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {formatAlertType(alert.type)} · {alert.target_date ? fmtDate(alert.target_date) : fmtDateTime(alert.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader
            action={
              <Link to={`${basePath}/collections`} className="text-xs font-medium text-[#159B91] hover:underline">
                All Entries
              </Link>
            }
          >
            <CardTitle>Missing Shifts & Recent Entries</CardTitle>
            <CardDescription>Shift reporting compliance</CardDescription>
          </CardHeader>
          <CardBody className="space-y-4">
            {overview?.missing_entries?.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/80 p-3">
                <p className="text-xs font-semibold text-amber-900">
                  Missing Shift Submissions ({overview.missing_entries.length})
                </p>
                <ul className="mt-2 space-y-1.5 max-h-32 overflow-y-auto">
                  {overview.missing_entries.slice(0, 6).map((m, idx) => (
                    <li key={`${m.centre_id}-${m.date}-${m.shift}-${idx}`} className="flex items-center justify-between text-xs text-amber-800">
                      <span className="truncate font-medium">{m.centre_name}</span>
                      <span className="shrink-0 tabular-nums">
                        {fmtDate(m.date)} · {formatShift(m.shift)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Latest Collections
              </p>
              {!overview?.recent_collections?.length ? (
                <p className="text-xs text-slate-500">No collections recorded yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {overview.recent_collections.slice(0, 5).map((col) => (
                    <li key={col.id} className="flex items-center justify-between py-2 text-xs">
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-800">{col.centre_name}</p>
                        <p className="text-[11px] text-slate-500">
                          {fmtDate(col.collection_date)} · <Badge tone="neutral" className="py-0 px-1.5 text-[10px]">{formatShift(col.shift)}</Badge>
                        </p>
                      </div>
                      <span className="font-semibold text-slate-900 tabular-nums">
                        {fmtLitres(col.quantity_l)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </CardBody>
        </Card>
      </div>
    </div>
  )
}
